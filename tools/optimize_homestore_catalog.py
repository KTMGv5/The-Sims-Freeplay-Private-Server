#!/usr/bin/env python3
"""Optimize Home Store catalog performance across manifest_400 DataPush packs.

1. Curates `surfaces.sb` and `objects.sb` inside `datapush_dlc_events.txt` using
   save-safe hiding flags (`Surface.abstract = 1` / `ObjectType.flags |= ExcludeFromHomeStore`),
   cutting repetitive recolor variants while keeping every placed item in existing saves valid.
2. Re-encodes backported v119 PVRTC4 `.m3g` textures (`datapush_dlc_v119_*_sku_texture_pvrtc.txt`)
   from 256x256 to 128x128 (`max_dim=128`), shrinking texture I/O & VRAM usage by ~4x.
3. Rebuilds `manifest_400` with bumped `data_push_id`, verifies all pack MD5s, and cleans up
   obsolete replaced `.bin` files.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import time
import zipfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.backport import SbinDoc
from sfp_server.cdn.converter import _get_pvrtc_lib, convert_sba_to_m3g
from sfp_server.cdn.homestore_opt import (
    curate_backported_objects_v3,
    curate_backported_surfaces_v3,
)
from sfp_server.cdn.pack import (
    build_datapush_pack,
    decompress_fmasz3,
    parse_asset_list_bytes,
    verify_pack_file,
)
from sfp_server.cdn.sbin import build_datapush_manifest_sb
from tools.convert_dlc_assets import _load_existing_datapush_pack

_V119_TEX_LISTS = (
    "datapush_dlc_v119_sku_texture_pvrtc.txt",
    "datapush_dlc_v119_p2_sku_texture_pvrtc.txt",
)


def _unpack_pack_entries(list_path: Path, output_dir: Path) -> list[tuple[str, bytes]]:
    manifest = parse_asset_list_bytes(list_path.read_bytes(), name=list_path.name)
    pack_path = output_dir / manifest.pack_filename
    out: list[tuple[str, bytes]] = []
    with pack_path.open("rb") as fh:
        for entry in manifest.entries:
            fh.seek(entry.pack_offset + 8)
            raw = decompress_fmasz3(fh.read(entry.compressed_size))
            out.append((entry.path, raw))
    return out


def _convert_sba_128_worker(task: tuple[str, str, int]) -> tuple[str, bytes]:
    rel_path, src_path, max_dim = task
    return rel_path, convert_sba_to_m3g(Path(src_path).read_bytes(), mode="pvrtc4", max_dim=max_dim)


def _build_v119_sba_index(v119_cache: Path) -> dict[str, Path]:
    idx: dict[str, Path] = {}
    for dirpath, _dirnames, filenames in os.walk(v119_cache):
        for fn in filenames:
            if fn.lower().endswith(".sba"):
                idx.setdefault(fn.lower(), Path(dirpath) / fn)
    return idx


def _read_manifest_info(manifest_path: Path) -> tuple[int, list[str]]:
    doc = SbinDoc(manifest_path.read_bytes())
    root_tbl = dict((k, v) for k, _, _, v in doc.read_ot1_table(0))
    cur_id = int(root_tbl.get("data_push_id", 1))
    arr_oid, _ = doc.find_root_array_oid("asset_lists")
    off, _ot, nxt = doc.obj_bounds(arr_oid)
    import struct

    et, cnt = struct.unpack_from("<II", doc.data, off)
    si = et >> 16
    stride = (nxt - (off + 8)) // cnt
    names: list[str] = []
    for i in range(cnt):
        rec = doc.read_fields_at(si, off + 8 + i * stride)
        names.append(str(rec["name"]))
    return cur_id, names


def main() -> int:
    parser = argparse.ArgumentParser(description="Optimize Home Store catalog assets and manifest_400.")
    parser.add_argument(
        "--ipa",
        type=Path,
        required=True,
        help="Path to stock v5.26.1 IPA for extracting baseline surfaces.sb/objects.sb",
    )
    parser.add_argument(
        "--v119-cache",
        type=Path,
        default=_REPO_ROOT / "assets" / "119.0.286149 (android)" / "cache",
    )
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--tex-max-dim", type=int, default=128)
    parser.add_argument("--max-per-stem", type=int, default=2)
    parser.add_argument("--max-objects-per-cat", type=int, default=75)
    parser.add_argument("--data-push-id", type=int, default=0, help="0 = auto-increment current ID by 1")
    args = parser.parse_args()

    t0 = time.monotonic()
    output_dir: Path = args.output_dir
    manifest_path = output_dir / "manifest_400"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")

    old_push_id, list_names = _read_manifest_info(manifest_path)
    new_push_id = args.data_push_id if args.data_push_id > 0 else (old_push_id + 1)

    with zipfile.ZipFile(args.ipa) as zf:
        stock_surfaces = zf.read("Payload/SIMS3_UNIVERSAL.app/published/data/surfaces.sb")
        stock_objects = zf.read("Payload/SIMS3_UNIVERSAL.app/published/data/objects.sb")

    print(f"[1/4] Loaded manifest_400 (id={old_push_id} -> {new_push_id}, {len(list_names)} packs)")
    print("[2/4] Indexing v119 .sba textures...")
    v119_sba_idx = _build_v119_sba_index(args.v119_cache)
    print(f"      Indexed {len(v119_sba_idx):,} .sba source files")

    old_bins = {
        (output_dir / f"{parse_asset_list_bytes((output_dir / ln).read_bytes(), name=ln).pack_md5}.bin").resolve()
        for ln in list_names
        if (output_dir / ln).is_file()
    }

    asset_lists = []
    pack_reports = []
    surface_report: dict = {}
    object_report: dict = {}

    for list_name in list_names:
        list_path = output_dir / list_name
        old_bytes = (output_dir / parse_asset_list_bytes(list_path.read_bytes(), name=list_name).pack_filename).stat().st_size

        if list_name == "datapush_dlc_events.txt":
            print(f"[3/4] Curating {list_name} (save-safe Surface.abstract / ObjectType.flags)...")
            raw_entries = _unpack_pack_entries(list_path, output_dir)
            new_entries: list[tuple[str, bytes]] = []
            for rel_path, blob in raw_entries:
                if rel_path == "/published/data/surfaces.sb":
                    blob, surface_report = curate_backported_surfaces_v3(
                        blob, stock_surfaces, max_per_stem=args.max_per_stem
                    )
                    print(
                        f"      surfaces.sb: visible {surface_report['backported_visible']}/"
                        f"{surface_report['backported_total']} backported "
                        f"({surface_report['backported_hidden']} hidden, {surface_report['total_rows']} total rows preserved)"
                    )
                elif rel_path == "/published/data/objects.sb":
                    blob, object_report = curate_backported_objects_v3(
                        blob,
                        stock_objects,
                        max_per_stem=args.max_per_stem,
                        max_visible_per_cat=args.max_objects_per_cat,
                    )
                    print(
                        f"      objects.sb: visible {object_report['backported_visible']}/"
                        f"{object_report['backported_total']} backported "
                        f"({object_report['backported_hidden']} hidden, {object_report['total_rows']} total rows preserved)"
                    )
                new_entries.append((rel_path, blob))
            al, list_txt, pack_bin = build_datapush_pack(list_name, new_entries, compress=True)
            pf = output_dir / f"{al.md5.hex()}.bin"
            pf.write_bytes(pack_bin)
            list_path.write_bytes(list_txt)
            asset_lists.append(al)
            pack_reports.append(
                {
                    "name": list_name,
                    "pack_filename": pf.name,
                    "assets": len(al.assets),
                    "old_bytes": old_bytes,
                    "new_bytes": len(pack_bin),
                }
            )
        elif list_name in _V119_TEX_LISTS:
            print(f"[3/4] Downscaling {list_name} -> max_dim={args.tex_max_dim} PVRTC4...")
            existing = _unpack_pack_entries(list_path, output_dir)
            tasks: list[tuple[str, str, int]] = []
            kept_entries: dict[str, bytes] = {}
            for rel_path, blob in existing:
                sba_key = os.path.basename(rel_path).lower().removesuffix(".m3g") + ".sba"
                src_sba = v119_sba_idx.get(sba_key)
                if src_sba is not None:
                    tasks.append((rel_path, str(src_sba), args.tex_max_dim))
                else:
                    kept_entries[rel_path] = blob
            if tasks:
                _get_pvrtc_lib()
                with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 4)) as pool:
                    for rel_path, m3g_bytes in pool.map(_convert_sba_128_worker, tasks, chunksize=8):
                        kept_entries[rel_path] = m3g_bytes
            ordered_entries = [(rel_path, kept_entries[rel_path]) for rel_path, _ in existing]
            al, list_txt, pack_bin = build_datapush_pack(list_name, ordered_entries, compress=True)
            pf = output_dir / f"{al.md5.hex()}.bin"
            pf.write_bytes(pack_bin)
            list_path.write_bytes(list_txt)
            asset_lists.append(al)
            print(f"      {list_name}: {old_bytes:,} B -> {len(pack_bin):,} B")
            pack_reports.append(
                {
                    "name": list_name,
                    "pack_filename": pf.name,
                    "assets": len(al.assets),
                    "old_bytes": old_bytes,
                    "new_bytes": len(pack_bin),
                }
            )
        else:
            al, _cov = _load_existing_datapush_pack(list_path, output_dir)
            pf = output_dir / f"{al.md5.hex()}.bin"
            asset_lists.append(al)
            pack_reports.append(
                {
                    "name": list_name,
                    "pack_filename": pf.name,
                    "assets": len(al.assets),
                    "old_bytes": old_bytes,
                    "new_bytes": old_bytes,
                }
            )

    print(f"[4/4] Rebuilding manifest_400 (data_push_id={new_push_id}) and verifying all packs...")
    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=new_push_id)
    manifest_path.write_bytes(manifest_bytes)

    new_bins: set[Path] = set()
    for list_name in list_names:
        manifest = parse_asset_list_bytes((output_dir / list_name).read_bytes(), name=list_name)
        pf = (output_dir / manifest.pack_filename).resolve()
        new_bins.add(pf)
        errs = verify_pack_file(manifest, pf)
        if errs:
            raise RuntimeError(f"Pack verification failed for {list_name}: {errs[:3]}")

    removed_bins: list[str] = []
    for stale in sorted(old_bins - new_bins):
        if stale.exists():
            stale.unlink()
            removed_bins.append(stale.name)

    total_old = sum(p["old_bytes"] for p in pack_reports)
    total_new = sum(p["new_bytes"] for p in pack_reports)
    report = {
        "elapsed_seconds": round(time.monotonic() - t0, 2),
        "old_data_push_id": old_push_id,
        "new_data_push_id": new_push_id,
        "total_pack_bytes_before": total_old,
        "total_pack_bytes_after": total_new,
        "manifest_400_bytes": len(manifest_bytes),
        "manifest_400_md5": hashlib.md5(manifest_bytes).hexdigest(),
        "removed_stale_bins": removed_bins,
        "surfaces_curation": surface_report,
        "objects_curation": object_report,
        "packs": pack_reports,
    }
    (output_dir / "homestore_opt_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"DONE in {report['elapsed_seconds']}s: total packs {total_old/1e6:.1f} MB -> {total_new/1e6:.1f} MB, "
        f"removed {len(removed_bins)} stale .bin file(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
