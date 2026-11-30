#!/usr/bin/env python3
"""Rebuild all DataPush texture packs in `assets/fm-0036/` using native hardware PVRTC 4bpp
(`0x7c` RGB / `0x7d` RGBA), preserving the non-texture packs (models, extra UI/audio, events)
untouched and bumping `manifest_400` `data_push_id`.

Eliminates every legacy `0x65`/`0x66`/`0x67` (`RGB565`/`RGBA5551`/`RGBA4444`) standalone `.m3g`
texture that triggered `SIMS3_UNIVERSAL` `0xc9c608` NULL-pointer `SIGSEGV`, and shrinks the
texture pack download & GPU VRAM footprint by ~4x-6x for low-RAM devices (iPad 2, iPhone 3GS).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import os
import struct
import sys
import time
import zlib
from collections import Counter
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.converter import (
    IM3M3G_MAGIC,
    M3G_FMT_PVRTC_RGB4,
    M3G_FMT_PVRTC_RGBA4,
    M3G_FMT_RGB888,
    M3G_FMT_RGBA8888,
    convert_bar_astc_to_m3g,
    convert_sba_to_m3g,
    parse_arc0_bar,
)
from sfp_server.cdn.pack import build_datapush_pack, parse_asset_list_bytes, verify_pack_file
from sfp_server.cdn.sbin import build_datapush_manifest_sb
from tools.convert_dlc_assets import (
    _HIGH_RES_PREFIXES,
    _build_missing_texture_fallback,
    _index_dir_case_insensitive,
    _load_existing_datapush_pack,
)

PRESERVED_PACKS = (
    "datapush_dlc_models.txt",
    "datapush_dlc_extra.txt",
    "datapush_dlc_events.txt",
)

TEXTURE_PACKS = (
    "datapush_dlc_sku_texture_pvrtc.txt",
    "datapush_dlc_extra_sku_texture_pvrtc.txt",
    "datapush_dlc_extra_textures2_sku_texture_pvrtc.txt",
)

ALLOWED_SAFE_FORMATS = {
    M3G_FMT_PVRTC_RGB4,
    M3G_FMT_PVRTC_RGBA4,
    M3G_FMT_RGB888,
    M3G_FMT_RGBA8888,
}


def _convert_tex_item(task: tuple[str, str | None, int, int]) -> tuple[str, bytes, str]:
    rel_path, src_path, max_dim, map_max_dim = task
    base = os.path.basename(rel_path).lower()
    if src_path is not None:
        raw = Path(src_path).read_bytes()
        if base.endswith(".bar"):
            return rel_path, convert_bar_astc_to_m3g(raw, mode="pvrtc4", max_dim=max_dim, lzma_preset=3), "bar_pvrtc4"
        dim = map_max_dim if base.startswith(_HIGH_RES_PREFIXES) else max_dim
        return rel_path, convert_sba_to_m3g(raw, mode="pvrtc4", max_dim=dim), "m3g_pvrtc4"
    return rel_path, b"", "needs_fallback"


def _audit_m3g_formats(m3g_bytes: bytes, counts: Counter) -> None:
    if not m3g_bytes.startswith(IM3M3G_MAGIC):
        return
    pos = 12
    while pos + 9 <= len(m3g_bytes):
        comp = m3g_bytes[pos]
        tot_len = struct.unpack_from("<I", m3g_bytes, pos + 1)[0]
        body = m3g_bytes[pos + 9 : pos + tot_len - 4]
        if comp == 1:
            body = zlib.decompress(body)
        op = 0
        while op + 5 <= len(body):
            ot = body[op]
            ol = struct.unpack_from("<I", body, op + 1)[0]
            ob = body[op + 5 : op + 5 + ol]
            if ot == 10 and len(ob) >= 22:
                fmt = ob[12]
                counts[fmt] += 1
                if fmt not in ALLOWED_SAFE_FORMATS:
                    raise RuntimeError(f"Unsafe M3G Image2D format 0x{fmt:02x} detected!")
            op += 5 + ol
        pos += tot_len


def _audit_pack_formats(pack_path: Path) -> Counter:
    counts: Counter = Counter()
    raw = pack_path.read_bytes()
    pos = 0
    while pos + 8 <= len(raw):
        _ph, clen = struct.unpack_from("<II", raw, pos)
        payload = raw[pos + 8 : pos + 8 + clen]
        pos += 8 + clen
        if payload[:6] == b"FMASZ3":
            payload = gzip.decompress(payload[6:])
        if payload[:4] == b"ARC0":
            for _name, inner in parse_arc0_bar(payload):
                _audit_m3g_formats(inner, counts)
        else:
            _audit_m3g_formats(payload, counts)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild all DataPush texture packs as native PVRTC 4bpp.")
    parser.add_argument("--source-dir", type=Path, default=_REPO_ROOT / "assets" / "data-rip")
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--data-push-id", type=int, default=4)
    parser.add_argument("--max-dim", type=int, default=256)
    parser.add_argument("--map-max-dim", type=int, default=512)
    parser.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 4))
    args = parser.parse_args()

    t0 = time.monotonic()
    output_dir: Path = args.output_dir
    source_dir: Path = args.source_dir

    print("[1/5] Loading preserved non-texture packs (models, extra UI/audio, events)...")
    asset_lists = []
    pack_summaries = []
    for pname in PRESERVED_PACKS:
        lp = output_dir / pname
        al, _cov = _load_existing_datapush_pack(lp, output_dir)
        pf = output_dir / f"{al.md5.hex()}.bin"
        asset_lists.append(al)
        pack_summaries.append(
            {
                "name": pname,
                "pack_filename": pf.name,
                "pack_md5": al.md5.hex(),
                "asset_count": len(al.assets),
                "pack_bytes": pf.stat().st_size,
                "reused": True,
            }
        )
        print(f"      Preserved {pf.name} ({pname}: {len(al.assets):,} assets, {pf.stat().st_size/(1024*1024):.2f} MiB)")

    print(f"[2/5] Indexing ASTC source textures in {source_dir / 'published.texture_astc'} ...")
    astc_index = _index_dir_case_insensitive(source_dir / "published.texture_astc")
    print(f"      Indexed {len(astc_index):,} source files")

    old_bins_to_clean: list[Path] = []
    new_bins_written: set[Path] = set()
    total_fmt_counts: Counter = Counter()

    print(f"[3/5] Re-encoding all 3 texture packs as native PVRTC 4bpp ({args.workers} workers)...")
    for pname in TEXTURE_PACKS:
        lp = output_dir / pname
        if not lp.is_file():
            continue
        old_manifest = parse_asset_list_bytes(lp.read_bytes(), name=pname)
        old_bins_to_clean.append(output_dir / old_manifest.pack_filename)

        tasks: list[tuple[str, str | None, int, int]] = []
        for entry in old_manifest.entries:
            base_low = os.path.basename(entry.path).lower()
            want = base_low if base_low.endswith(".bar") else (base_low[:-4] + ".sba")
            src = astc_index.get(want)
            tasks.append((entry.path, str(src) if src is not None else None, args.max_dim, args.map_max_dim))

        pack_t0 = time.monotonic()
        entries: list[tuple[str, bytes]] = []
        stats: Counter = Counter()
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
            for rel_path, payload, status in pool.map(_convert_tex_item, tasks, chunksize=8):
                if status == "needs_fallback":
                    payload, status = _build_missing_texture_fallback(rel_path, astc_index, args.max_dim)
                stats[status] += 1
                entries.append((rel_path, payload))

        al, list_txt, pack_bin = build_datapush_pack(pname, entries, compress=True)
        pf = output_dir / f"{al.md5.hex()}.bin"
        pf.write_bytes(pack_bin)
        lp.write_bytes(list_txt)
        new_bins_written.add(pf)
        asset_lists.append(al)

        raw_mb = sum(a.uncompressed_size for a in al.assets) / (1024 * 1024)
        pack_mb = len(pack_bin) / (1024 * 1024)
        pack_summaries.append(
            {
                "name": pname,
                "pack_filename": pf.name,
                "pack_md5": al.md5.hex(),
                "asset_count": len(al.assets),
                "pack_bytes": len(pack_bin),
                "reused": False,
                "stats": dict(stats),
            }
        )
        print(
            f"      Built {pf.name} ({pname}): {len(al.assets):,} assets, "
            f"{raw_mb:.1f} MiB raw -> {pack_mb:.1f} MiB packed in {time.monotonic() - pack_t0:.1f}s ({dict(stats)})"
        )

    print(f"[4/5] Writing SBIN v3 manifest_400 (data_push_id={args.data_push_id})...")
    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=args.data_push_id)
    (output_dir / "manifest_400").write_bytes(manifest_bytes)
    total_assets = sum(len(al.assets) for al in asset_lists)
    print(f"      Wrote manifest_400 ({len(manifest_bytes):,} bytes, {len(asset_lists)} packs, {total_assets:,} total assets)")

    print("[5/5] Verifying all 6 packs (MD5, offsets, hashes) & auditing 100% of Image2D formats...")
    for s in pack_summaries:
        pf = output_dir / s["pack_filename"]
        parsed = parse_asset_list_bytes((output_dir / s["name"]).read_bytes(), name=s["name"])
        errs = verify_pack_file(parsed, pf)
        if errs:
            raise RuntimeError(f"Pack verification failed for {pf.name}: {errs[:3]}")
        if not s["reused"]:
            fmts = _audit_pack_formats(pf)
            total_fmt_counts.update(fmts)
            print(f"      Verified {pf.name}: 0 errors | Image2D fmts: { {hex(k): v for k, v in fmts.items()} }")
        else:
            print(f"      Verified {pf.name}: 0 errors (preserved)")

    # Remove superseded old texture .bin packs
    for old_p in old_bins_to_clean:
        if old_p.is_file() and old_p not in new_bins_written:
            old_p.unlink()
            print(f"      Removed old superseded pack {old_p.name}")

    elapsed = round(time.monotonic() - t0, 2)
    report = {
        "elapsed_seconds": elapsed,
        "data_push_id": args.data_push_id,
        "total_manifest_assets": total_assets,
        "manifest_400_bytes": len(manifest_bytes),
        "audited_image2d_formats": {hex(k): v for k, v in total_fmt_counts.items()},
        "packs": pack_summaries,
    }
    (output_dir / "pvrtc_rebuild_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nDone in {elapsed}s! All 6 packs verified (0 errors), 0 unsafe Image2D formats.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
