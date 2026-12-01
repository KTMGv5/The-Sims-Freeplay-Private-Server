#!/usr/bin/env python3
"""Build incremental DataPush packs for live events (SimTown Market, Hobby/Holiday events),
Day Spa & Private Island unlocks, and extra textures referenced by converted .m3g models.

Preserves all existing DataPush packs untouched so devices only download the small delta.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.converter import convert_sba_to_m3g
from sfp_server.cdn.pack import build_datapush_pack, parse_asset_list_bytes, verify_pack_file
from sfp_server.cdn.sbin import (
    build_datapush_manifest_sb,
    clear_sbin_unlock_symbols,
    convert_sbin_event_buildable_costs_to_simoleons,
    disable_sbin_killswitches,
    patch_sbin_community_event_buildables,
    shift_sbin_event_dates,
)
from tools.convert_dlc_assets import (
    _HIGH_RES_PREFIXES,
    _index_dir_case_insensitive,
    _load_existing_datapush_pack,
)

EXISTING_BASE_PACKS = (
    "datapush_dlc_models.txt",
    "datapush_dlc_sku_texture_pvrtc.txt",
    "datapush_dlc_extra.txt",
    "datapush_dlc_extra_sku_texture_pvrtc.txt",
)

# SBIN data files in IPA/published/data to patch
DATE_SHIFT_FILES = (
    "published/data/simtown_market.sb",
    "published/data/timed_events.sb",
    "published/data/community_events.sb",
    "published/data/hobby_events.sb",
    "published/data/timed_events_seasonal_quests.sb",
)

UNLOCK_CLEAR_FILES = (
    "published/data/houses.sb",
    "published/data/community_events.sb",
    "published/data/objects.sb",
    "published/data/surfaces.sb",
    "published/data/cas_economy.sb",
    "published/data/cas_outfits.sb",
    "published/data/actions.sb",
)

COMMUNITY_BUILDABLE_OBJECT_FILES = ("published/data/objects.sb",)
COMMUNITY_BUILDABLE_LOT_FILES = ("published/data/buildable_lots.sb",)
KILLSWITCH_DISABLE_FILES = ("published/data/killswitch.sb",)


def _convert_sba_worker(task: tuple[str, str, int]) -> tuple[str, bytes]:
    rel_path, src_path, max_dim = task
    return rel_path, convert_sba_to_m3g(Path(src_path).read_bytes(), mode="pvrtc4", max_dim=max_dim)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build live events, Day Spa/Island unlocks, and extra textures DataPush update.")
    parser.add_argument("--ipa-root", type=Path, required=True, help="Path to extracted SIMS3_UNIVERSAL.app")
    parser.add_argument("--source-dir", type=Path, default=_REPO_ROOT / "assets" / "data-rip")
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--data-push-id", type=int, default=3)
    parser.add_argument("--year-delta", type=int, default=10)
    parser.add_argument("--max-dim", type=int, default=256)
    parser.add_argument("--map-max-dim", type=int, default=512)
    args = parser.parse_args()

    t0 = time.monotonic()
    ipa_root: Path = args.ipa_root
    output_dir: Path = args.output_dir
    source_dir: Path = args.source_dir

    print("[1/5] Loading existing 4 DataPush packs (kept 100% untouched)...")
    asset_lists = []
    pack_summaries = []
    already_covered: set[str] = set()
    for pname in EXISTING_BASE_PACKS:
        lp = output_dir / pname
        al, cov = _load_existing_datapush_pack(lp, output_dir)
        asset_lists.append(al)
        already_covered.update(cov)
        pf = output_dir / f"{al.md5.hex()}.bin"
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
        print(f"      Reused {pf.name} ({len(al.assets):,} assets)")

    print("[2/5] Patching SBIN event schedules (+10y), Day Spa / Island / Rainforest unlocks, buildables, & Draper killswitches...")
    all_patch_rels = sorted(
        set(DATE_SHIFT_FILES)
        | set(UNLOCK_CLEAR_FILES)
        | set(COMMUNITY_BUILDABLE_OBJECT_FILES)
        | set(COMMUNITY_BUILDABLE_LOT_FILES)
        | set(KILLSWITCH_DISABLE_FILES)
    )
    event_entries: list[tuple[str, bytes]] = []
    patch_log: dict[str, dict] = {}
    for rel in all_patch_rels:
        raw = (ipa_root / rel).read_bytes()
        dates_shifted = 0
        unlocks_cleared = 0
        buildables_patched = 0
        event_costs_converted = 0
        killswitches_disabled = 0
        cur = raw
        if rel in DATE_SHIFT_FILES:
            cur, dates_shifted = shift_sbin_event_dates(cur, year_delta=args.year_delta)
        if rel in UNLOCK_CLEAR_FILES:
            cur, unlocks_cleared = clear_sbin_unlock_symbols(cur)
        if rel in COMMUNITY_BUILDABLE_OBJECT_FILES:
            cur, buildables_patched = patch_sbin_community_event_buildables(cur)
        if rel in COMMUNITY_BUILDABLE_LOT_FILES:
            cur, event_costs_converted = convert_sbin_event_buildable_costs_to_simoleons(cur)
        if rel in KILLSWITCH_DISABLE_FILES:
            cur, killswitches_disabled = disable_sbin_killswitches(cur)
        assert (
            dates_shifted > 0
            or unlocks_cleared > 0
            or buildables_patched > 0
            or event_costs_converted > 0
            or killswitches_disabled > 0
        ), f"No changes applied to {rel}"
        dp_path = "/" + rel
        event_entries.append((dp_path, cur))
        patch_log[dp_path] = {
            "dates_shifted": dates_shifted,
            "unlocks_cleared": unlocks_cleared,
            "buildables_patched": buildables_patched,
            "event_costs_converted": event_costs_converted,
            "killswitches_disabled": killswitches_disabled,
        }
        print(
            f"      Patched {dp_path}: dates_shifted={dates_shifted}, "
            f"unlocks_cleared={unlocks_cleared}, buildables_patched={buildables_patched}, "
            f"event_costs_converted={event_costs_converted}, killswitches_disabled={killswitches_disabled}"
        )

    print("[3/5] Scanning converted .m3g models for any extra unbundled textures in data-rip...")
    ipa_avail = {p.name.lower() for p in (ipa_root / "published").rglob("*") if p.is_file()}
    ipa_avail |= {p.name.lower() for p in (ipa_root / "published.texture_pvrtc").rglob("*") if p.is_file()}
    covered_names = ipa_avail | {os.path.basename(p).lower() for p in already_covered}

    pub_index = _index_dir_case_insensitive(source_dir / "published")
    astc_index = _index_dir_case_insensitive(source_dir / "published.texture_astc")

    extra_tex_tasks: dict[str, tuple[str, str, int]] = {}
    for dp_path in already_covered:
        if not dp_path.lower().endswith(".m3g"):
            continue
        src = pub_index.get(os.path.basename(dp_path).lower())
        if src is None:
            continue
        raw = src.read_bytes()
        for m in re.findall(rb"[A-Za-z0-9_./-]+\.m3g", raw):
            ref = m.decode("ascii")
            bname = os.path.basename(ref)
            blow = bname.lower()
            if blow in covered_names or blow in extra_tex_tasks:
                continue
            sba_src = astc_index.get(blow[:-4] + ".sba")
            if sba_src is None:
                continue
            # Preserve subdir relative to textures/ if referenced via ../textures/...
            target_path = f"/published.texture_pvrtc/textures/{bname}"
            dim = args.map_max_dim if blow.startswith(_HIGH_RES_PREFIXES) else args.max_dim
            extra_tex_tasks[blow] = (target_path, str(sba_src), dim)

    print(f"      Converting {len(extra_tex_tasks):,} extra referenced ASTC textures...")
    extra_tex_entries: list[tuple[str, bytes]] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 4)) as pool:
        for rel_path, m3g_bytes in pool.map(_convert_sba_worker, extra_tex_tasks.values(), chunksize=4):
            extra_tex_entries.append((rel_path, m3g_bytes))

    print("[4/5] Writing new delta .bin packs and updating manifest_400...")
    for list_name, entries in (
        ("datapush_dlc_events.txt", event_entries),
        ("datapush_dlc_extra_textures2_sku_texture_pvrtc.txt", extra_tex_entries),
    ):
        if not entries:
            continue
        al, list_txt, pack_bin = build_datapush_pack(list_name, entries, compress=True)
        pf = output_dir / f"{al.md5.hex()}.bin"
        pf.write_bytes(pack_bin)
        (output_dir / list_name).write_bytes(list_txt)
        asset_lists.append(al)
        pack_summaries.append(
            {
                "name": list_name,
                "pack_filename": pf.name,
                "pack_md5": al.md5.hex(),
                "asset_count": len(al.assets),
                "pack_bytes": len(pack_bin),
                "reused": False,
            }
        )
        print(
            f"      Wrote {pf.name} ({list_name}): {len(al.assets):,} assets, "
            f"{sum(a.uncompressed_size for a in al.assets)/(1024*1024):.2f} MiB raw -> {len(pack_bin)/(1024*1024):.2f} MiB packed"
        )

    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=args.data_push_id)
    (output_dir / "manifest_400").write_bytes(manifest_bytes)
    total_assets = sum(len(al.assets) for al in asset_lists)
    print(f"      Wrote manifest_400 ({len(manifest_bytes):,} bytes, data_push_id={args.data_push_id}, {len(asset_lists)} packs, {total_assets:,} total assets)")

    print("[5/5] Verifying ALL 6 .bin packs...")
    for s in pack_summaries:
        errs = verify_pack_file(
            parse_asset_list_bytes((output_dir / s["name"]).read_bytes(), name=s["name"]),
            output_dir / s["pack_filename"],
        )
        print(f"      Verified {s['pack_filename']}: {len(errs)} error(s)")
        if errs:
            raise RuntimeError(f"Verification failed for {s['pack_filename']}: {errs[:3]}")

    report = {
        "elapsed_seconds": round(time.monotonic() - t0, 2),
        "data_push_id": args.data_push_id,
        "year_delta": args.year_delta,
        "total_manifest_assets": total_assets,
        "manifest_400_bytes": len(manifest_bytes),
        "event_and_unlock_patches": patch_log,
        "extra_textures_converted": len(extra_tex_entries),
        "packs": pack_summaries,
    }
    (output_dir / "events_patch_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nDone in {report['elapsed_seconds']}s! All 6 packs verified (0 errors).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
