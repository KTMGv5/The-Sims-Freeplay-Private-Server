#!/usr/bin/env python3
"""Clean-room CLI to backport compatible v119.0.286149 content into v5.26.1 manifest_400.

Reuses all 5 existing heavy DataPush packs untouched, preserves every existing
event/unlock/buildable/killswitch patch on the base IPA SBINs, merges curated
v119 surfaces + Home Store objects + English localization strings into `SBIN v3`,
converts their missing `.sba` ASTC textures to PVRTC4 `.m3g` in parallel, and
emits compact incremental `.bin` packs + `manifest_400`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import struct
import sys
import time
from pathlib import Path

from typing import Any

from PIL import Image, ImageOps

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.backport import (
    MAX_U16_STRINGS,
    SbinDoc,
    _read_v119_object_map,
    load_v119_english_strings,
    merge_objects_economy_v3,
    merge_objects_v3,
    merge_strings_v3,
    merge_surfaces_v3,
    select_compatible_v119_objects,
    select_compatible_v119_surfaces,
)
from sfp_server.cdn.converter import (
    _get_pvrtc_lib,
    convert_sba_to_m3g,
    convert_texturepack_v4_to_v3,
    extract_v3_texturepack_sprite,
    extract_v4_texturepack_sprites,
)
from sfp_server.cdn.pack import (
    build_datapush_pack,
    decompress_fmasz3,
    parse_asset_list_bytes,
    verify_pack_file,
)
from sfp_server.cdn.sbin import (
    EXTRA_LOT_AND_HOUSE_UNLOCK_PREFIXES,
    build_datapush_manifest_sb,
    cap_sbin_object_unlock_level,
    clear_sbin_unlock_symbols,
    convert_sbin_event_buildable_costs_to_simoleons,
    disable_sbin_killswitches,
    fnv1_32,
    patch_sbin_community_event_buildables,
    shift_sbin_event_dates,
)
from tools.build_events_and_extra_tex_pack import (
    COMMUNITY_BUILDABLE_LOT_FILES,
    COMMUNITY_BUILDABLE_OBJECT_FILES,
    DATE_SHIFT_FILES,
    KILLSWITCH_DISABLE_FILES,
    UNLOCK_CLEAR_FILES,
)
from tools.convert_dlc_assets import (
    _HIGH_RES_PREFIXES,
    _collect_v5261_sprite_remaps,
    _load_existing_datapush_pack,
)

_UNI_DLC_TP_PATH = "/published/texturepacks_universal/universal_dlc_streaming.sb"


def _to_grayscale_rgba(img: Image.Image) -> Image.Image:
    """Convert an RGBA sprite to alpha-preserving grayscale."""
    rgba = img.convert("RGBA")
    luma = ImageOps.grayscale(rgba.convert("RGB"))
    return Image.merge("RGBA", (luma, luma, luma, rgba.getchannel("A")))


def _all_v3_texturepack_images_premultiplied(tp_v3_bytes: bytes) -> bool:
    """Return True iff every `Image` entry in an SBIN v3 TexturePack sets `is_alpha_premultiplied == 1`."""
    doc = SbinDoc(tp_v3_bytes)
    img_si = doc.struct_idx_by_name.get("Image")
    if img_si is None:
        return False
    premul_off = next(
        (fo for fname, _ft, fo, _fe in doc.structs[img_si][1] if fname == "is_alpha_premultiplied"),
        None,
    )
    if premul_off is None:
        return False
    imgs_oid, _voff = doc.find_root_array_oid("images")
    arr_off, ot, _nxt = doc.obj_bounds(imgs_oid)
    if ot != 2:
        return False
    _et, cnt = struct.unpack_from("<II", doc.data, arr_off)
    if cnt == 0:
        return False
    for (oid,) in struct.iter_unpack("<I", doc.data[arr_off + 8 : arr_off + 8 + cnt * 4]):
        off, obj_ot, _ = doc.obj_bounds(oid)
        if obj_ot != 0 or doc.data[off + 2 + premul_off] == 0:
            return False
    return True


def _rebuild_universal_dlc_streaming_in_extra_pack(
    output_dir: Path,
    ipa_root: Path,
    v119_cache: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Patch `universal_dlc_streaming.sb` inside `datapush_dlc_extra.txt` with `.png->.tif` remaps & missing UI icons."""
    extra_txt_path = output_dir / "datapush_dlc_extra.txt"
    uni_sba = v119_cache / "published" / "texturepacks_universal" / "universal_dlc_streaming.sba"
    if not extra_txt_path.is_file() or not uni_sba.is_file():
        return {"skipped": 1}

    old_manifest = parse_asset_list_bytes(extra_txt_path.read_bytes(), name=extra_txt_path.name)
    old_bin_path = output_dir / old_manifest.pack_filename
    if not old_bin_path.is_file():
        raise FileNotFoundError(f"Missing pack {old_bin_path} for {extra_txt_path.name}")

    if not force:
        with old_bin_path.open("rb") as fh:
            for e in old_manifest.entries:
                if e.path.lower() == _UNI_DLC_TP_PATH:
                    fh.seek(e.pack_offset + 8)
                    cur_tp = decompress_fmasz3(fh.read(e.compressed_size))
                    if (
                        "professions/professions_hospital/icon_hosp_menu_colour.tif" in SbinDoc(cur_tp).str_to_idx
                        and _all_v3_texturepack_images_premultiplied(cur_tp)
                    ):
                        return {"reused_already_patched": True, "universal_dlc_bytes": len(cur_tp)}
                    break

    allowed, name_remap = _collect_v5261_sprite_remaps(ipa_root, uni_sba)

    # Synthesize missing 56x56 profession menu icons from IPA's career_*.tif sprites
    extra_sprites: list[tuple[str, Image.Image]] = []
    uni_v3_path = ipa_root / "published" / "texturepacks_universal" / "universal_streaming.sb"
    if uni_v3_path.is_file():
        uni_v3_bytes = uni_v3_path.read_bytes()
        for src_icon, dst_colour, dst_grey in (
            (
                "icon/career_hospital.tif",
                "professions/professions_hospital/icon_hosp_menu_colour.tif",
                "professions/professions_hospital/icon_hosp_menu_grey.tif",
            ),
            (
                "icon/career_movie.tif",
                "professions/professions_movie_studio/icon_movie_menu_colour.tif",
                "professions/professions_movie_studio/icon_movie_menu_grey.tif",
            ),
            (
                "icon/career_police.tif",
                "professions/professions_police/icon_police_menu_colour.tif",
                "professions/professions_police/icon_police_menu_grey.tif",
            ),
        ):
            icon = extract_v3_texturepack_sprite(uni_v3_bytes, src_icon)
            if icon is not None:
                resized = icon.resize((56, 56), Image.Resampling.LANCZOS)
                extra_sprites.append((dst_colour, resized))
                extra_sprites.append((dst_grey, _to_grayscale_rgba(resized)))

    # Add missing UI/HUD icons from v119 common.sba & common_streaming.sba
    for sba_rel, wanted in (
        (
            "published/texturepacks_ui/common.sba",
            {"hud_icons/icon_sparkle.tif", "hud_icons/icon_ingredients_large.tif", "hud_icons/icon_store_wizard.tif"},
        ),
        ("published/texturepacks_ui/common_streaming.sba", {"hud_icons/icon_seeds.tif"}),
    ):
        sba_p = v119_cache / sba_rel
        if sba_p.is_file():
            extracted = extract_v4_texturepack_sprites(sba_p.read_bytes(), wanted)
            for k in sorted(extracted):
                extra_sprites.append((k, extracted[k]))

    new_uni_v3 = convert_texturepack_v4_to_v3(
        uni_sba.read_bytes(),
        allowed_names=allowed,
        name_remap=name_remap,
        extra_sprites=extra_sprites,
    )
    validate_v3_sbin_integrity("universal_dlc_streaming.sb", new_uni_v3)

    rebuilt_entries: list[tuple[str, bytes]] = []
    with old_bin_path.open("rb") as fh:
        for e in old_manifest.entries:
            if e.path.lower() == _UNI_DLC_TP_PATH:
                rebuilt_entries.append((_UNI_DLC_TP_PATH, new_uni_v3))
            else:
                fh.seek(e.pack_offset + 8)
                rebuilt_entries.append((e.path, decompress_fmasz3(fh.read(e.compressed_size))))

    al, list_txt, pack_bin = build_datapush_pack(extra_txt_path.name, rebuilt_entries, compress=True)
    new_bin_path = output_dir / f"{al.md5.hex()}.bin"
    new_bin_path.write_bytes(pack_bin)
    extra_txt_path.write_bytes(list_txt)
    if old_bin_path != new_bin_path and old_bin_path.is_file():
        old_bin_path.unlink()

    errs = verify_pack_file(parse_asset_list_bytes(list_txt, name=extra_txt_path.name), new_bin_path)
    if errs:
        raise RuntimeError(f"Rebuilt {extra_txt_path.name} failed verification: {errs[:3]}")

    return {
        "png_to_tif_remaps": len(name_remap),
        "extra_sprites_added": len(extra_sprites),
        "universal_dlc_bytes": len(new_uni_v3),
    }

REUSED_BASE_PACKS: tuple[str, ...] = (
    "datapush_dlc_models.txt",
    "datapush_dlc_sku_texture_pvrtc.txt",
    "datapush_dlc_extra.txt",
    "datapush_dlc_extra_sku_texture_pvrtc.txt",
    "datapush_dlc_extra_textures2_sku_texture_pvrtc.txt",
)

PHASE1_DELTA_PACKS: tuple[str, ...] = (
    "datapush_dlc_v119_models.txt",
    "datapush_dlc_v119_sku_texture_pvrtc.txt",
)


def _read_existing_backported_ids(output_dir: Path, ipa_root: Path) -> tuple[set[str], set[str]]:
    """Read existing backported surface & object IDs from `datapush_dlc_events.txt` so newer phases keep them."""
    events_txt = output_dir / "datapush_dlc_events.txt"
    if not events_txt.is_file():
        return set(), set()
    m = parse_asset_list_bytes(events_txt.read_bytes(), name=events_txt.name)
    bin_path = output_dir / m.pack_filename
    if not bin_path.is_file():
        return set(), set()

    cur_surfs: bytes | None = None
    cur_objs: bytes | None = None
    with bin_path.open("rb") as fh:
        for e in m.entries:
            low = e.path.lower()
            if low in ("/published/data/surfaces.sb", "/published/data/objects.sb"):
                fh.seek(e.pack_offset + 8)
                payload = decompress_fmasz3(fh.read(e.compressed_size))
                if low.endswith("surfaces.sb"):
                    cur_surfs = payload
                else:
                    cur_objs = payload

    pinned_surfs: set[str] = set()
    if cur_surfs is not None:
        ipa_surf_ids = {r["surfaceid"] for r in SbinDoc((ipa_root / "published/data/surfaces.sb").read_bytes()).read_inline_array("surfaces")}
        cur_surf_ids = {r["surfaceid"] for r in SbinDoc(cur_surfs).read_inline_array("surfaces")}
        pinned_surfs = cur_surf_ids - ipa_surf_ids

    pinned_objs: set[str] = set()
    if cur_objs is not None:
        ipa_obj_ids = set(_read_v119_object_map(SbinDoc((ipa_root / "published/data/objects.sb").read_bytes())).keys())
        cur_obj_ids = set(_read_v119_object_map(SbinDoc(cur_objs)).keys())
        pinned_objs = cur_obj_ids - ipa_obj_ids

    return pinned_surfs, pinned_objs


def _convert_sba_worker(task: tuple[str, str, int]) -> tuple[str, bytes]:
    rel_path, src_path, max_dim = task
    return rel_path, convert_sba_to_m3g(Path(src_path).read_bytes(), mode="pvrtc4", max_dim=max_dim)


def validate_v3_sbin_integrity(name: str, raw: bytes) -> dict[str, int]:
    """Verify SBIN v3 version, chunk FNV-1 CRCs, strictly ascending OHDR, ARMv7 alignment, & string cap."""
    doc = SbinDoc(raw)
    if doc.version != 3:
        raise ValueError(f"{name}: expected SBIN v3, got v{doc.version}")
    for chunk in doc.chunks:
        actual = fnv1_32(chunk.payload)
        if actual != chunk.crc:
            raise ValueError(
                f"{name}: CRC mismatch on {chunk.tag!r}: expected 0x{actual:08x}, got 0x{chunk.crc:08x}"
            )
    if len(doc.strs) >= MAX_U16_STRINGS:
        raise ValueError(f"{name}: string count {len(doc.strs)} >= {MAX_U16_STRINGS}")

    prev_off = -1
    for oid, h in enumerate(doc.ohdr):
        off, ot = h >> 3, h & 7
        if off <= prev_off:
            raise ValueError(f"{name}: non-ascending OHDR[{oid}] offset {off} <= {prev_off}")
        if ot == 0 and (off % 4) != 2:
            raise ValueError(f"{name}: ARMv7 misalignment on ot==0 oid={oid} off={off} (mod 4 = {off % 4})")
        if ot in (1, 2) and (off % 4) != 0:
            raise ValueError(f"{name}: ARMv7 misalignment on ot=={ot} oid={oid} off={off} (mod 4 = {off % 4})")
        prev_off = off

    return {
        "bytes": len(raw),
        "strings": len(doc.strs),
        "objects": len(doc.ohdr),
    }


_COMBINED_LOT_AND_HOUSE_UNLOCK_PREFIXES: tuple[str, ...] = (
    "UNLOCK_COM_EVENT_DAY_SPA",
    "UNLOCK_COM_EVENT_TROPICAL",
    "UNLOCK_COM_EVENT_COMMUNITY_TROPICAL",
    "UNLOCK_EVENT_ISLAND_COM_PRIZE_PACK_2",
    "UNLOCK_MAGIC_RAINFOREST_TICKET",
    "UNLOCK_COM_EVENT_THUMBELINA",
) + EXTRA_LOT_AND_HOUSE_UNLOCK_PREFIXES


def _patch_base_event_sbins(ipa_root: Path, year_delta: int) -> dict[str, bytes]:
    """Apply all base event date shifts, Day Spa/Island unlocks, buildables & killswitches."""
    all_patch_rels = sorted(
        set(DATE_SHIFT_FILES)
        | set(UNLOCK_CLEAR_FILES)
        | set(COMMUNITY_BUILDABLE_OBJECT_FILES)
        | set(COMMUNITY_BUILDABLE_LOT_FILES)
        | set(KILLSWITCH_DISABLE_FILES)
    )
    out: dict[str, bytes] = {}
    for rel in all_patch_rels:
        cur = (ipa_root / rel).read_bytes()
        if rel in DATE_SHIFT_FILES:
            cur, _ = shift_sbin_event_dates(cur, year_delta=year_delta)
        if rel in UNLOCK_CLEAR_FILES:
            if rel in ("published/data/houses.sb", "published/data/objects.sb"):
                cur, _ = clear_sbin_unlock_symbols(
                    cur,
                    symbol_prefixes=_COMBINED_LOT_AND_HOUSE_UNLOCK_PREFIXES,
                )
            else:
                cur, _ = clear_sbin_unlock_symbols(cur)
        if rel in COMMUNITY_BUILDABLE_OBJECT_FILES:
            cur, _ = patch_sbin_community_event_buildables(cur)
        if rel in COMMUNITY_BUILDABLE_LOT_FILES:
            cur, _ = convert_sbin_event_buildable_costs_to_simoleons(cur)
        if rel in KILLSWITCH_DISABLE_FILES:
            cur, _ = disable_sbin_killswitches(cur)
        out["/" + rel] = cur
    return out


def _run_rebuild_ui_tp_only(
    output_dir: Path,
    ipa_root: Path,
    v119_cache: Path,
    *,
    data_push_id: int,
    t0: float,
) -> int:
    """Fast path: rebuild only `universal_dlc_streaming.sb` inside `datapush_dlc_extra.txt` & refresh `manifest_400`."""
    manifest_path = output_dir / "manifest_400"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest_400 in {output_dir}")
    pack_names = [s for s in SbinDoc(manifest_path.read_bytes()).strs if s.endswith(".txt")]

    print("[1/3] Rebuilding universal_dlc_streaming.sb inside datapush_dlc_extra.txt...")
    tp_fix_stats = _rebuild_universal_dlc_streaming_in_extra_pack(
        output_dir,
        ipa_root,
        v119_cache,
        force=True,
    )
    print(f"      {tp_fix_stats}")

    print(f"[2/3] Reloading all {len(pack_names)} packs referenced by manifest_400 & verifying...")
    asset_lists = []
    pack_summaries = []
    for pname in pack_names:
        al, _cov = _load_existing_datapush_pack(output_dir / pname, output_dir)
        pf = output_dir / f"{al.md5.hex()}.bin"
        errs = verify_pack_file(parse_asset_list_bytes((output_dir / pname).read_bytes(), name=pname), pf)
        print(f"      Verified {pf.name} ({pname}): {len(errs)} error(s)")
        if errs:
            raise RuntimeError(f"Verification failed for {pf.name}: {errs[:3]}")
        asset_lists.append(al)
        pack_summaries.append(
            {
                "name": pname,
                "pack_filename": pf.name,
                "pack_md5": al.md5.hex(),
                "asset_count": len(al.assets),
                "pack_bytes": pf.stat().st_size,
                "reused": pname != "datapush_dlc_extra.txt",
            }
        )

    print(f"[3/3] Writing refreshed manifest_400 (data_push_id={data_push_id})...")
    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=data_push_id)
    manifest_path.write_bytes(manifest_bytes)

    report_path = output_dir / "backport_v119_report.json"
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["elapsed_seconds"] = round(time.monotonic() - t0, 2)
        report["data_push_id"] = data_push_id
        report["total_manifest_assets"] = sum(len(al.assets) for al in asset_lists)
        report["manifest_400_bytes"] = len(manifest_bytes)
        if isinstance(report.get("backported"), dict):
            report["backported"]["universal_dlc_streaming_fix"] = tp_fix_stats
        report["packs"] = pack_summaries
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nDone in {round(time.monotonic() - t0, 2)}s! All {len(pack_summaries)} packs verified "
        f"(0 errors), manifest_400 data_push_id={data_push_id}."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Backport v119.0.286149 content into v5.26.1 manifest_400.")
    parser.add_argument("--ipa-root", type=Path, required=True, help="Path to extracted SIMS3_UNIVERSAL.app")
    parser.add_argument(
        "--v119-cache",
        type=Path,
        default=_REPO_ROOT / "assets" / "119.0.286149 (android)" / "cache",
        help="Path to extracted v119 cache directory",
    )
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--data-push-id", type=int, default=7)
    parser.add_argument("--max-surfaces", type=int, default=400)
    parser.add_argument("--max-objects", type=int, default=400)
    parser.add_argument("--max-dim", type=int, default=256)
    parser.add_argument("--map-max-dim", type=int, default=512)
    parser.add_argument("--year-delta", type=int, default=10)
    parser.add_argument(
        "--phase-prefix",
        default="",
        help="Optional incremental suffix (e.g. 'p2'); keeps Phase 1 packs untouched and writes new delta packs",
    )
    parser.add_argument(
        "--force-rebuild-ui-tp",
        action="store_true",
        help="Force rebuilding universal_dlc_streaming.sb inside datapush_dlc_extra.txt",
    )
    parser.add_argument(
        "--rebuild-ui-tp-only",
        action="store_true",
        help="Rebuild only universal_dlc_streaming.sb in datapush_dlc_extra.txt and refresh manifest_400",
    )
    args = parser.parse_args()

    t0 = time.monotonic()
    ipa_root: Path = args.ipa_root
    v119_cache: Path = args.v119_cache
    output_dir: Path = args.output_dir
    phase_prefix: str = args.phase_prefix.strip("_ ")

    if args.rebuild_ui_tp_only:
        return _run_rebuild_ui_tp_only(
            output_dir,
            ipa_root,
            v119_cache,
            data_push_id=args.data_push_id,
            t0=t0,
        )

    print("[0/6] Checking universal_dlc_streaming.sb in datapush_dlc_extra.txt...")
    tp_fix_stats = _rebuild_universal_dlc_streaming_in_extra_pack(
        output_dir,
        ipa_root,
        v119_cache,
        force=args.force_rebuild_ui_tp,
    )
    print(f"      {tp_fix_stats}")

    packs_to_reuse = list(REUSED_BASE_PACKS)
    pinned_surfs: set[str] = set()
    pinned_objs: set[str] = set()
    if phase_prefix:
        pinned_surfs, pinned_objs = _read_existing_backported_ids(output_dir, ipa_root)
        for p1_name in PHASE1_DELTA_PACKS:
            if (output_dir / p1_name).is_file():
                packs_to_reuse.append(p1_name)

    print(f"[1/6] Loading {len(packs_to_reuse)} existing DataPush packs (kept 100% untouched)...")
    asset_lists = []
    pack_summaries = []
    already_covered: set[str] = set()
    for pname in packs_to_reuse:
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

    print("[2/6] Applying base v5.26.1 event/unlock/buildable/killswitch patches...")
    sbin_files = _patch_base_event_sbins(ipa_root, year_delta=args.year_delta)
    base_econ_v3, _ = cap_sbin_object_unlock_level(
        (ipa_root / "published" / "data" / "objects_economy.sb").read_bytes(),
        object_ids=("OBJECT_MM_TRAINSTATION",),
        max_level=5,
    )
    base_strings_v3 = (ipa_root / "published" / "strings" / "ENG_US" / "sims3_deluxe_ios.sb").read_bytes()
    base_actions_v3 = (ipa_root / "published" / "data" / "actions.sb").read_bytes()

    print("[3/6] Selecting compatible v119 surfaces, objects & English localization strings...")
    v119_strings = load_v119_english_strings(v119_cache / "published" / "strings" / "ENG_US")

    surf_rows, surf_models, surf_tex, surf_str_pairs, surf_stats = select_compatible_v119_surfaces(
        ipa_surfaces_v3=sbin_files["/published/data/surfaces.sb"],
        v119_surfaces_v4=(v119_cache / "published" / "data" / "surfaces.sb").read_bytes(),
        v119_cache_root=v119_cache,
        ipa_root=ipa_root,
        v119_strings=v119_strings,
        covered_paths=already_covered,
        max_surfaces=args.max_surfaces,
        pinned_ids=pinned_surfs or None,
    )
    print(f"      Selected {len(surf_rows):,} surfaces ({len(pinned_surfs)} pinned): {surf_stats}")

    obj_rows, econ_rows, obj_models, obj_tex, obj_str_pairs, obj_stats = select_compatible_v119_objects(
        ipa_objects_v3=sbin_files["/published/data/objects.sb"],
        v119_objects_v4=(v119_cache / "published" / "data" / "objects.sb").read_bytes(),
        v119_objects_economy_v4=(v119_cache / "published" / "data" / "objects_economy.sb").read_bytes(),
        ipa_actions_v3=base_actions_v3,
        v119_cache_root=v119_cache,
        ipa_root=ipa_root,
        v119_strings=v119_strings,
        covered_paths=already_covered,
        max_objects=args.max_objects,
        pinned_ids=pinned_objs or None,
    )
    print(f"      Selected {len(obj_rows):,} objects ({len(pinned_objs)} pinned): {obj_stats}")

    print("[4/6] Merging v119 items into SBIN v3 databases and validating alignment/CRCs...")
    merged_surfaces, added_surfaces = merge_surfaces_v3(sbin_files["/published/data/surfaces.sb"], surf_rows)
    merged_objects, added_objects = merge_objects_v3(sbin_files["/published/data/objects.sb"], obj_rows)
    merged_econ, added_econ = merge_objects_economy_v3(base_econ_v3, econ_rows)
    merged_strings, added_strings = merge_strings_v3(base_strings_v3, surf_str_pairs + obj_str_pairs)

    sbin_files["/published/data/surfaces.sb"] = merged_surfaces
    sbin_files["/published/data/objects.sb"] = merged_objects
    sbin_files["/published/data/objects_economy.sb"] = merged_econ
    sbin_files["/published/strings/ENG_US/sims3_deluxe_ios.sb"] = merged_strings

    sbin_validation = {
        path: validate_v3_sbin_integrity(path, blob)
        for path, blob in (
            ("/published/data/surfaces.sb", merged_surfaces),
            ("/published/data/objects.sb", merged_objects),
            ("/published/data/objects_economy.sb", merged_econ),
            ("/published/strings/ENG_US/sims3_deluxe_ios.sb", merged_strings),
        )
    }
    for path, metrics in sbin_validation.items():
        print(f"      Validated {path}: {metrics}")

    print("[5/6] Collecting new .m3g models and converting .sba textures -> PVRTC4 .m3g...")
    all_models_map = {**surf_models, **obj_models}
    model_entries: list[tuple[str, bytes]] = [
        (dp_path, src_path.read_bytes()) for dp_path, src_path in sorted(all_models_map.items())
    ]

    all_tex_map = {**surf_tex, **obj_tex}
    tex_tasks: list[tuple[str, str, int]] = []
    for dp_path, src_path in sorted(all_tex_map.items()):
        bname = os.path.basename(dp_path).lower()
        dim = args.map_max_dim if bname.startswith(_HIGH_RES_PREFIXES) else args.max_dim
        tex_tasks.append((dp_path, str(src_path), dim))

    print(
        f"      Staging {len(model_entries):,} new models and converting {len(tex_tasks):,} ASTC textures..."
    )
    tex_entries: list[tuple[str, bytes]] = []
    if tex_tasks:
        _get_pvrtc_lib()
        with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 4)) as pool:
            for rel_path, m3g_bytes in pool.map(_convert_sba_worker, tex_tasks, chunksize=4):
                tex_entries.append((rel_path, m3g_bytes))

    data_entries = sorted(sbin_files.items())

    print("[6/6] Packaging delta .bin packs, building manifest_400, and verifying all packs...")
    models_list_name = f"datapush_dlc_v119_{phase_prefix}_models.txt" if phase_prefix else "datapush_dlc_v119_models.txt"
    tex_list_name = (
        f"datapush_dlc_v119_{phase_prefix}_sku_texture_pvrtc.txt"
        if phase_prefix
        else "datapush_dlc_v119_sku_texture_pvrtc.txt"
    )
    for list_name, entries in (
        ("datapush_dlc_events.txt", data_entries),
        (models_list_name, model_entries),
        (tex_list_name, tex_entries),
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
            f"{sum(a.uncompressed_size for a in al.assets) / (1024 * 1024):.2f} MiB raw -> "
            f"{len(pack_bin) / (1024 * 1024):.2f} MiB packed"
        )

    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=args.data_push_id)
    (output_dir / "manifest_400").write_bytes(manifest_bytes)
    total_assets = sum(len(al.assets) for al in asset_lists)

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
        "total_manifest_assets": total_assets,
        "manifest_400_bytes": len(manifest_bytes),
        "backported": {
            "universal_dlc_streaming_fix": tp_fix_stats,
            "surfaces_added": added_surfaces,
            "surfaces_by_type": surf_stats,
            "objects_added": added_objects,
            "objects_economy_added": added_econ,
            "objects_by_category": obj_stats,
            "english_strings_added": added_strings,
            "models_packed": len(model_entries),
            "textures_converted": len(tex_entries),
        },
        "sbin_validation": sbin_validation,
        "packs": pack_summaries,
    }
    (output_dir / "backport_v119_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nDone in {report['elapsed_seconds']}s! All {len(pack_summaries)} packs verified (0 errors).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
