#!/usr/bin/env python3
"""Clean-room Sims FreePlay v5.26.1 DLC asset converter and 100% DataPush pack generator.

Converts a modern Sims FreePlay Android asset rip into native v5.26.1 iOS formats and
packages all 6,255 paths across all 6 v5.26.1 DLC lists (`dlcbridging_*` +
`dlc_postlevel10_*`) into `<output-dir>/manifest_400` + `FMASZ3` `.bin` packs:

- Full mode: converts all models, animations (`SBIN v4->v3`), ASTC `.sba` & `.bar`
  textures, `v4->v3` hobby thumbnail & universal UI texturepacks, plus clean-room
  fallbacks for the few legacy/Wwise assets absent from modern builds.
- `--append-extra` mode: preserves existing `datapush_dlc_models.txt` and
  `datapush_dlc_sku_texture_pvrtc.txt` packs untouched (so devices that already
  downloaded them don't re-download 592 MiB) and appends compact completion packs
  (`datapush_dlc_extra.txt` + `datapush_dlc_extra_sku_texture_pvrtc.txt`) covering
  100% of remaining paths, updating `manifest_400`.

All generated assets stay strictly in `--output-dir` (gitignored `assets/fm-0036/`).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import struct
import sys
import time
from pathlib import Path

from PIL import Image

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.converter import (
    IM3M3G_MAGIC,
    IM4M3G_MAGIC,
    _get_pvrtc_lib,
    build_arc0_bar,
    build_empty_im4m3g,
    build_silent_mp3,
    convert_bar_astc_to_m3g,
    convert_sba_to_m3g,
    convert_texturepack_v4_to_v3,
    encode_im3m3g_texture,
)
from sfp_server.cdn.m3g import (
    merge_m3g_character_submeshes,
    strip_m3g_vertex_normals,
)
from sfp_server.cdn.pack import (
    build_datapush_pack,
    decompress_fmasz3,
    parse_asset_list_bytes,
    verify_pack_file,
)
from sfp_server.cdn.sbin import (
    DataPushAsset,
    DataPushAssetList,
    build_datapush_manifest_sb,
    downgrade_sbin_v4_to_v3,
    load_channelmap_keys,
    parse_sbin_chunks,
    strip_unmapped_animation_channels,
)

# Split v119 character heads/naked/hair donor submeshes merged back into v5.26.1 bundles
CHARACTER_SUBMESH_MERGES: dict[str, list[tuple[str, dict[str, tuple[str, str | None]]]]] = {
    "character_sim_adult_teen_female_compilation.m3g": [
        ("character_sim_adult_teen_female_heads.m3g", {
            "M_female_teen_naked_head_default": ("USERID_SF_HEAD", None),
            "M_female_teen_naked_head_chinese": ("M_female_teen_chinese_head", None),
            "M_female_teen_naked_head_japanese": ("M_female_teen_japanese_head", None),
            "M_female_teen_naked_head_korean": ("M_female_teen_korean_head", None),
        }),
        ("character_sim_adult_teen_female_naked.m3g", {
            "USERID_SF_TORSO_NAKED": ("USERID_SF_TORSO_NAKED", None),
            "USERID_SF_LEGS_NAKED": ("USERID_SF_LEGS_NAKED", None),
            "USERID_SF_FEET_NAKED": ("USERID_SF_FEET_NAKED", None),
        }),
        ("character_sim_adult_unisex_ageless_hair_r.m3g", {
            "M_unisex_ageless_roman_01_hair": ("USERID_SF_TEEN_HAIR_ROMAN", None),
        }),
    ],
    "character_sim_adult_teen_male_compilation.m3g": [
        ("character_sim_adult_teen_male_universal.m3g", {
            "USERID_SM_HEAD": ("USERID_SM_HEAD", None),
            "USERID_SM_TORSO_NAKED": ("USERID_SM_TORSO_NAKED", None),
            "USERID_SM_LEGS_NAKED": ("USERID_SM_LEGS_NAKED", None),
            "USERID_SM_FEET_NAKED": ("USERID_SM_FEET_NAKED", None),
        }),
    ],
    "character_sim_adult_elderly_female_compilation.m3g": [
        ("character_sim_adult_elderly_female_heads.m3g", {
            "M_female_elder_naked_head_default": ("USERID_SF_HEAD", None),
            "M_female_elder_naked_head_chinese": ("M_female_elder_chinese_head", None),
            "M_female_elder_naked_head_japanese": ("M_female_elder_japanese_head", None),
            "M_female_elder_naked_head_korean": ("M_female_elder_korean_head", None),
        }),
        ("character_sim_adult_elderly_female_naked.m3g", {
            "USERID_SF_TORSO_NAKED": ("USERID_SF_TORSO_NAKED", None),
            "USERID_SF_LEGS_NAKED": ("USERID_SF_LEGS_NAKED", None),
            "USERID_SF_FEET_NAKED": ("USERID_SF_FEET_NAKED", None),
        }),
    ],
    "character_sim_adult_elderly_male_compilation.m3g": [
        ("character_sim_adult_elderly_male_heads.m3g", {
            "M_male_elder_naked_head_default": ("USERID_SM_HEAD", None),
            "M_male_elder_naked_head_chinese": ("M_male_elder_chinese_head", None),
            "M_male_elder_naked_head_japanese": ("M_male_elder_japanese_head", None),
            "M_male_elder_naked_head_korean": ("M_male_elder_korean_head", None),
        }),
        ("character_sim_adult_elderly_male_naked.m3g", {
            "USERID_SM_TORSO_NAKED": ("USERID_SM_TORSO_NAKED", None),
            "USERID_SM_LEGS_NAKED": ("USERID_SM_LEGS_NAKED", None),
            "USERID_SM_FEET_NAKED": ("USERID_SM_FEET_NAKED", None),
        }),
    ],
    "character_sim_adult_teen_female_costume_zombie_01.m3g": [
        ("character_sim_adult_unisex_ageless_hair_z.m3g", {
            "M_unisex_ageless_zombie_01_hair": ("M_female_teen_costume_zombie_01_hair", None),
        }),
    ],
    "character_sim_adult_teen_female_costume_wizard.m3g": [
        ("character_sim_adult_unisex_ageless_hair_w.m3g", {
            "M_unisex_ageless_wizard_01_hair": ("M_female_teen_wizard_hair", None),
        }),
    ],
}


def load_ipa_channelmaps(ipa_root: Path | None) -> dict[str, set[tuple[str, int, int, str]]]:
    """Load all `*.channelmap.sb` lookup tables from an extracted v5.26.1 IPA root."""
    cmaps: dict[str, set[tuple[str, int, int, str]]] = {}
    if ipa_root is None:
        return cmaps
    anim_dir = ipa_root / "published" / "models" / "animations"
    if not anim_dir.is_dir():
        return cmaps
    for p in anim_dir.glob("*.channelmap.sb"):
        base = p.name.removesuffix(".channelmap.sb")
        cmaps[base] = load_channelmap_keys(p.read_bytes())
    return cmaps


def patch_converted_model_or_anim(
    rel_path: str,
    payload: bytes,
    pub_index: dict[str, Path],
    ipa_cmaps: dict[str, set[tuple[str, int, int, str]]],
) -> tuple[bytes, str | None]:
    """Apply v5.26.1 compatibility patches (channel stripping, normal removal, donor merges)."""
    base = os.path.basename(rel_path)
    low = base.lower()
    if low.endswith(".sb") and "/animations/" in rel_path.lower() and not low.endswith(".channelmap.sb"):
        stem = base[:-3]
        valid = ipa_cmaps.get(stem) or ipa_cmaps.get(stem.lower())
        if valid is None:
            parts = stem.split("__")
            prefix = parts[0]
            valid = ipa_cmaps.get(prefix)
            if valid is None and prefix.startswith("character_sim_adult_"):
                valid = ipa_cmaps.get("character_sim_adult")
            if valid is None and len(parts) >= 2 and parts[0].startswith("prop_"):
                # Prop + character paired animation: allow prop target OR host character channels
                host = parts[1]
                host_valid = ipa_cmaps.get(host)
                if host_valid is None and host.startswith("character_sim_adult_"):
                    host_valid = ipa_cmaps.get("character_sim_adult")
                if host_valid is not None:
                    valid = host_valid
        if valid is not None:
            patched = strip_unmapped_animation_channels(payload, valid)
            if patched != payload:
                return patched, "stripped_unmapped_anim_channels"
        return payload, None

    if low.startswith("character_sim_") and low.endswith(".m3g"):
        merge_specs = CHARACTER_SUBMESH_MERGES.get(low)
        if merge_specs:
            donors: list[tuple[bytes, dict[str, tuple[str, str | None]]]] = []
            for donor_fn, smap in merge_specs:
                dp = pub_index.get(donor_fn.lower())
                if dp is not None:
                    donors.append((dp.read_bytes(), smap))
            if donors:
                return merge_m3g_character_submeshes(payload, donors), "merged_character_submeshes"
        stripped = strip_m3g_vertex_normals(payload)
        if stripped != payload:
            return stripped, "stripped_m3g_normals"
    return payload, None

MODEL_LIST_FILES = (
    "asset_list_dlcbridging_models.txt",
    "asset_list_dlc_postlevel10_models.txt",
)
TEXTURE_LIST_FILES = (
    "asset_list_dlcbridging_sku_texture_pvrtc.txt",
    "asset_list_dlc_postlevel10_sku_texture_pvrtc.txt",
)
BASE_DLC_LIST_FILES = ("asset_list_dlc_postlevel10.txt",)
SOUND_DLC_LIST_FILES = ("asset_list_dlc_postlevel10_sound.txt",)

_HIGH_RES_PREFIXES = (
    "texture_island_",
    "texture_housemap_",
    "texture_townmap_",
    "texture_centralpark_",
)

# Exact fuzzy substitutions for renamed assets between v5.26.1 and modern builds
_MODEL_FALLBACK_ALIASES = {
    "object_prius_grey.m3g": "object_car_prius.m3g",
    "object_prius_blue.m3g": "object_car_prius.m3g",
    "prop_carrot__character_sim_adult.m3g": "gardening_fruit_carrot.m3g",
    "prop_bbq_flip__character_sim_adult__u18_death_compilation.sb": "prop_bbq_flip__character_sim_adult__u50_bbq.sb",
    "indprop_toddler_big_wheel.bin": "indprop_toddler_big_wheel_driver.bin",
    "indprop_exercise_bike.bin": "indprop_exercise_bike_driver.bin",
}
_TEX_FALLBACK_ALIASES = {
    "texture_indprop_dollhousecastle.m3g": "texture_indprop_dolls_dollhousecastle.sba",
    "paintover_sm_head_eyebrows.bar": "paintover_unisex_ageless_eyebrows.bar",
}


def _index_dir_case_insensitive(root: Path) -> dict[str, Path]:
    """Walk `root` (including sharded 00..99 buckets) and map lowercase filename -> Path."""
    index: dict[str, Path] = {}
    if not root.is_dir():
        return index
    for dirpath, _dirnames, filenames in os.walk(root):
        dp = Path(dirpath)
        for fn in filenames:
            cand = dp / fn
            key = fn.lower()
            prev = index.get(key)
            if prev is None or len(cand.parts) < len(prev.parts):
                index[key] = cand
    return index


def _read_target_paths(asset_lists_dir: Path, filenames: tuple[str, ...]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for fn in filenames:
        p = asset_lists_dir / fn
        if not p.is_file():
            continue
        for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            rel = line.split("\t")[0].strip()
            if not rel.startswith("/"):
                rel = "/" + rel
            if rel not in seen:
                seen.add(rel)
                ordered.append(rel)
    return ordered


def _collect_v5261_referenced_sprites(ipa_root: Path | None, uni_sba: Path) -> set[str] | None:
    """Filter `universal_dlc_streaming.sba` sprites to those referenced by v5.26.1 data/layouts."""
    if ipa_root is None or not ipa_root.is_dir():
        return None
    hay = bytearray()
    for folder in ("published/data", "published/layouts", "published/ui"):
        p = ipa_root / folder
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file():
                    hay.extend(f.read_bytes())
                    hay.append(0)
    bin_path = ipa_root / "SIMS3_UNIVERSAL"
    if bin_path.is_file():
        hay.extend(bin_path.read_bytes())
    hay_bytes = bytes(hay).lower()

    _, chunks = parse_sbin_chunks(uni_sba.read_bytes())
    ch = {c.tag: c.payload for c in chunks}
    strs = [
        ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
        for o, ln in struct.iter_unpack("<II", ch[b"CHDR"])
    ]
    ohdr, data = ch[b"OHDR"], ch[b"DATA"]
    off1 = struct.unpack_from("<I", ohdr, 4)[0] >> 3
    _, _, boxes_oid = struct.unpack_from("<HII", data, off1)
    boxes_off = struct.unpack_from("<I", ohdr, boxes_oid * 4)[0] >> 3
    _, cnt = struct.unpack_from("<II", data, boxes_off)
    box_ids = struct.unpack_from(f"<{cnt}I", data, boxes_off + 8)

    allowed: set[str] = set()
    for bid in box_ids:
        boff = struct.unpack_from("<I", ohdr, bid * 4)[0] >> 3
        ni = struct.unpack_from("<I", data, boff + 2)[0]
        name = strs[ni]
        low = name.lower()
        stem = os.path.splitext(low)[0].encode("utf-8")
        bname = os.path.basename(low).encode("utf-8")
        if low.encode("utf-8") in hay_bytes or stem in hay_bytes or bname in hay_bytes:
            allowed.add(low)
    return allowed


def _collect_v5261_sprite_remaps(ipa_root: Path, uni_sba: Path) -> tuple[set[str], dict[str, str]]:
    """Return `(allowed_src_names_low, name_remap_low_to_tif)` for `universal_dlc_streaming.sba`."""
    import re

    allowed = _collect_v5261_referenced_sprites(ipa_root, uni_sba) or set()
    if not ipa_root.is_dir():
        return allowed, {}

    tif_re = re.compile(r"[A-Za-z0-9_./-]+\.tif", re.IGNORECASE)
    ipa_tifs_by_stem: dict[str, str] = {}
    for folder in ("published/data", "published/layouts", "published/ui"):
        p = ipa_root / folder
        if not p.is_dir():
            continue
        for f in p.rglob("*"):
            if not f.is_file():
                continue
            raw = f.read_bytes()
            if raw.startswith(b"SBIN"):
                try:
                    _, chs = parse_sbin_chunks(raw)
                    ch = {c.tag: c.payload for c in chs}
                    for o, ln in struct.iter_unpack("<II", ch[b"CHDR"]):
                        s = ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
                        if s.lower().endswith(".tif"):
                            ipa_tifs_by_stem.setdefault(os.path.splitext(s.lower())[0], s)
                    continue
                except Exception:
                    pass
            for m in tif_re.findall(raw.decode("latin1")):
                ipa_tifs_by_stem.setdefault(os.path.splitext(m.lower())[0], m)

    _, chunks = parse_sbin_chunks(uni_sba.read_bytes())
    ch = {c.tag: c.payload for c in chunks}
    strs = [
        ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
        for o, ln in struct.iter_unpack("<II", ch[b"CHDR"])
    ]
    ohdr, data = ch[b"OHDR"], ch[b"DATA"]
    off1 = struct.unpack_from("<I", ohdr, 4)[0] >> 3
    _, _, boxes_oid = struct.unpack_from("<HII", data, off1)
    boxes_off = struct.unpack_from("<I", ohdr, boxes_oid * 4)[0] >> 3
    _, cnt = struct.unpack_from("<II", data, boxes_off)
    box_ids = struct.unpack_from(f"<{cnt}I", data, boxes_off + 8)

    name_remap: dict[str, str] = {}
    for bid in box_ids:
        boff = struct.unpack_from("<I", ohdr, bid * 4)[0] >> 3
        ni = struct.unpack_from("<I", data, boff + 2)[0]
        low = strs[ni].lower()
        stem = os.path.splitext(low)[0]
        if not low.endswith(".tif") and stem in ipa_tifs_by_stem:
            allowed.add(low)
            name_remap[low] = ipa_tifs_by_stem[stem]
    return allowed, name_remap


def _load_existing_datapush_pack(list_path: Path, output_dir: Path) -> tuple[DataPushAssetList, set[str]]:
    """Reconstruct a `DataPushAssetList` from an existing `<list>.txt` + `<md5>.bin` without re-packing."""
    list_bytes = list_path.read_bytes()
    manifest = parse_asset_list_bytes(list_bytes, name=list_path.name)
    pack_path = output_dir / manifest.pack_filename
    if not pack_path.is_file():
        raise FileNotFoundError(f"Expected existing pack {pack_path} for {list_path.name}")

    assets: list[DataPushAsset] = []
    covered: set[str] = set()
    with pack_path.open("rb") as fh:
        for entry in manifest.entries:
            fh.seek(entry.pack_offset + 8)
            comp_payload = fh.read(entry.compressed_size)
            raw_payload = decompress_fmasz3(comp_payload)
            assets.append(
                DataPushAsset(
                    path=entry.path,
                    compressed_md5=bytes.fromhex(entry.md5_hex),
                    uncompressed_md5=hashlib.md5(raw_payload).digest(),
                    compressed_size=entry.compressed_size,
                    uncompressed_size=entry.uncompressed_size,
                )
            )
            covered.add(entry.path)
    return DataPushAssetList(name=list_path.name, md5=bytes.fromhex(manifest.pack_md5), assets=assets), covered


def _convert_model_worker(task: tuple[str, str]) -> tuple[str, bytes | None, str]:
    rel_path, src_path = task
    raw = Path(src_path).read_bytes()
    low = rel_path.lower()
    try:
        if low.endswith(".sb"):
            return rel_path, downgrade_sbin_v4_to_v3(raw), "sbin_v4_to_v3"
        if low.endswith(".m3g"):
            if not (raw.startswith(IM3M3G_MAGIC) or raw.startswith(IM4M3G_MAGIC)):
                return rel_path, None, f"skip_invalid_m3g_magic:{raw[:12]!r}"
            if os.path.basename(low).startswith("character_sim_"):
                return rel_path, strip_m3g_vertex_normals(raw), "character_m3g_no_normals"
            return rel_path, raw, "copy_m3g"
        if low.endswith(".bin"):
            return rel_path, raw, "copy_bin"
        return rel_path, raw, "copy_raw"
    except Exception as exc:
        return rel_path, None, f"error:{exc}"


def _convert_texture_worker(task: tuple[str, str, int, int]) -> tuple[str, bytes | None, str]:
    rel_path, src_path, max_dim, map_max_dim = task
    raw = Path(src_path).read_bytes()
    base = os.path.basename(rel_path).lower()
    try:
        if base.endswith(".bar"):
            return rel_path, convert_bar_astc_to_m3g(raw, mode="pvrtc4", max_dim=max_dim, lzma_preset=3), "bar_astc_to_pvrtc4"
        if base.endswith(".m3g"):
            dim = map_max_dim if base.startswith(_HIGH_RES_PREFIXES) else max_dim
            return rel_path, convert_sba_to_m3g(raw, mode="pvrtc4", max_dim=dim), "sba_astc_to_pvrtc4"
        return rel_path, None, f"skip_unknown_tex:{base}"
    except Exception as exc:
        return rel_path, None, f"error:{exc}"


def _convert_tp_worker(task: tuple[str, str, set[str] | None, dict[str, str] | None]) -> tuple[str, bytes | None, str]:
    rel_path, src_path, allowed, name_remap = task
    try:
        raw = Path(src_path).read_bytes()
        out = convert_texturepack_v4_to_v3(raw, allowed_names=allowed, name_remap=name_remap)
        return rel_path, out, "texturepack_v4_to_v3"
    except Exception as exc:
        return rel_path, None, f"error:{exc}"


def _build_missing_model_fallback(rel_path: str, pub_index: dict[str, Path], generic_bin_path: Path | None) -> tuple[bytes, str]:
    base_low = os.path.basename(rel_path).lower()
    alias = _MODEL_FALLBACK_ALIASES.get(base_low)
    if alias and alias in pub_index:
        raw = pub_index[alias].read_bytes()
        if base_low.endswith(".sb"):
            return downgrade_sbin_v4_to_v3(raw), "alias_sbin_v4_to_v3"
        return raw, "alias_copy"
    if base_low.endswith(".m3g"):
        return build_empty_im4m3g(os.path.splitext(base_low)[0]), "fallback_empty_m3g"
    if base_low.endswith(".bin") and generic_bin_path is not None:
        return generic_bin_path.read_bytes(), "fallback_generic_bin"
    return build_empty_im4m3g(os.path.splitext(base_low)[0]), "fallback_empty_m3g"


def _build_missing_texture_fallback(rel_path: str, astc_index: dict[str, Path], max_dim: int) -> tuple[bytes, str]:
    base_low = os.path.basename(rel_path).lower()
    alias = _TEX_FALLBACK_ALIASES.get(base_low)
    if alias and alias in astc_index:
        raw = astc_index[alias].read_bytes()
        if base_low.endswith(".bar"):
            return convert_bar_astc_to_m3g(raw, mode="pvrtc4", max_dim=max_dim, lzma_preset=3), "alias_bar"
        return convert_sba_to_m3g(raw, mode="pvrtc4", max_dim=max_dim), "alias_sba"
    if base_low.endswith(".bar"):
        stem = os.path.splitext(os.path.basename(rel_path))[0]
        trans = encode_im3m3g_texture(Image.new("RGBA", (16, 16), (0, 0, 0, 0)), mode="pvrtc4", max_dim=16)
        return build_arc0_bar([(f"{stem}.m3g", trans)], preset=3), "fallback_transparent_bar"
    if "/textures_overlay/" in rel_path.lower():
        trans = encode_im3m3g_texture(Image.new("RGBA", (16, 16), (0, 0, 0, 0)), mode="pvrtc4", max_dim=16)
        return trans, "fallback_transparent_overlay_m3g"
    neutral = encode_im3m3g_texture(Image.new("RGBA", (16, 16), (128, 128, 128, 255)), mode="pvrtc4", max_dim=16)
    return neutral, "fallback_neutral_m3g"


def run_conversion(
    *,
    source_dir: Path,
    asset_lists_dir: Path,
    output_dir: Path,
    data_push_id: int = 2,
    max_dim: int = 256,
    map_max_dim: int = 512,
    compress: bool = True,
    workers: int | None = None,
    append_extra: bool = False,
) -> dict:
    t0 = time.monotonic()
    max_workers = workers or max(1, (os.cpu_count() or 4))

    print(f"[1/5] Indexing source assets (case-insensitive) in {source_dir} ...")
    pub_index = _index_dir_case_insensitive(source_dir / "published")
    astc_index = _index_dir_case_insensitive(source_dir / "published.texture_astc")
    print(f"      Indexed {len(pub_index):,} files in published/, {len(astc_index):,} files in published.texture_astc/")

    # Pick a clean minimal .bin prop mesh from data-rip as fallback for retired bistro .bin files
    generic_bin = pub_index.get("indprop_door_boat.bin") or next(
        (p for k, p in pub_index.items() if k.endswith(".bin") and p.stat().st_size < 4096), None
    )

    ipa_root = asset_lists_dir.parent.parent if asset_lists_dir.name == "assets" else None
    all_model_targets = _read_target_paths(asset_lists_dir, MODEL_LIST_FILES)
    all_tex_targets = _read_target_paths(asset_lists_dir, TEXTURE_LIST_FILES)
    all_base_targets = _read_target_paths(asset_lists_dir, BASE_DLC_LIST_FILES)
    all_sound_targets = _read_target_paths(asset_lists_dir, SOUND_DLC_LIST_FILES)
    print(
        f"      Target v5.26.1 DLC paths: {len(all_model_targets):,} models, {len(all_tex_targets):,} textures, "
        f"{len(all_base_targets):,} texturepacks, {len(all_sound_targets):,} sounds "
        f"(total {len(all_model_targets)+len(all_tex_targets)+len(all_base_targets)+len(all_sound_targets):,})"
    )

    asset_lists: list[DataPushAssetList] = []
    pack_summaries: list[dict] = []
    covered_paths: set[str] = set()

    if append_extra:
        print("[1b/5] Preserving existing base DataPush packs (avoids re-downloading 592 MiB on devices)...")
        for existing_name in ("datapush_dlc_models.txt", "datapush_dlc_sku_texture_pvrtc.txt"):
            lp = output_dir / existing_name
            if lp.is_file():
                al, cov = _load_existing_datapush_pack(lp, output_dir)
                asset_lists.append(al)
                covered_paths.update(cov)
                pack_file = output_dir / f"{al.md5.hex()}.bin"
                pack_summaries.append(
                    {
                        "name": existing_name,
                        "pack_filename": pack_file.name,
                        "pack_md5": al.md5.hex(),
                        "asset_count": len(al.assets),
                        "uncompressed_bytes": sum(a.uncompressed_size for a in al.assets),
                        "compressed_bytes": sum(a.compressed_size for a in al.assets),
                        "pack_bytes": pack_file.stat().st_size,
                        "reused_existing": True,
                    }
                )
                print(f"      Reused {pack_file.name} ({len(al.assets):,} assets already covered)")

    # Filter to uncovered targets
    model_targets = [p for p in all_model_targets if p not in covered_paths]
    tex_targets = [p for p in all_tex_targets if p not in covered_paths]
    base_targets = [p for p in all_base_targets if p not in covered_paths]
    sound_targets = [p for p in all_sound_targets if p not in covered_paths]

    # Queue tasks
    model_tasks: list[tuple[str, str]] = []
    model_fallbacks: list[str] = []
    for rel in model_targets:
        src = pub_index.get(os.path.basename(rel).lower())
        if src is not None:
            model_tasks.append((rel, str(src)))
        else:
            model_fallbacks.append(rel)

    tex_tasks: list[tuple[str, str, int, int]] = []
    tex_fallbacks: list[str] = []
    for rel in tex_targets:
        base_low = os.path.basename(rel).lower()
        want = base_low if base_low.endswith(".bar") else (base_low[:-4] + ".sba")
        src = astc_index.get(want)
        if src is not None:
            tex_tasks.append((rel, str(src), max_dim, map_max_dim))
        else:
            tex_fallbacks.append(rel)

    tp_tasks: list[tuple[str, str, set[str] | None, dict[str, str] | None]] = []
    for rel in base_targets:
        base_low = os.path.basename(rel).lower()
        src = pub_index.get(base_low) or pub_index.get(base_low + "a")
        if src is not None:
            allowed = None
            name_remap = None
            if "universal_dlc_streaming" in base_low and ipa_root is not None:
                print("      Filtering universal_dlc_streaming.sba to v5.26.1 referenced sprites...")
                allowed, name_remap = _collect_v5261_sprite_remaps(ipa_root, src)
                print(
                    f"      Kept {len(allowed):,} v5.26.1 sprites "
                    f"({len(name_remap):,} extension remaps) from universal_dlc_streaming.sba"
                )
            tp_tasks.append((rel, str(src), allowed, name_remap))

    print(
        f"[2/5] Converting {len(model_tasks):,} models/anims (+{len(model_fallbacks)} fallbacks), "
        f"{len(tex_tasks):,} textures (+{len(tex_fallbacks)} fallbacks), "
        f"{len(tp_tasks):,} texturepacks, {len(sound_targets):,} sounds..."
    )

    stats: dict[str, int] = {}
    errors: list[str] = []
    new_pub_entries: list[tuple[str, bytes]] = []
    new_tex_entries: list[tuple[str, bytes]] = []

    _get_pvrtc_lib()
    ipa_cmaps = load_ipa_channelmaps(ipa_root)
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as pool:
        for rel_path, payload, status in pool.map(_convert_model_worker, model_tasks, chunksize=8):
            stats[status] = stats.get(status, 0) + 1
            if payload is None:
                errors.append(f"{rel_path}: {status}")
            else:
                payload, patch_stat = patch_converted_model_or_anim(rel_path, payload, pub_index, ipa_cmaps)
                if patch_stat:
                    stats[patch_stat] = stats.get(patch_stat, 0) + 1
                new_pub_entries.append((rel_path, payload))

        for rel_path, payload, status in pool.map(_convert_texture_worker, tex_tasks, chunksize=8):
            stats[status] = stats.get(status, 0) + 1
            if payload is None:
                errors.append(f"{rel_path}: {status}")
            else:
                new_tex_entries.append((rel_path, payload))

        for rel_path, payload, status in pool.map(_convert_tp_worker, tp_tasks, chunksize=1):
            stats[status] = stats.get(status, 0) + 1
            if payload is None:
                errors.append(f"{rel_path}: {status}")
            else:
                new_pub_entries.append((rel_path, payload))

    # Fallbacks for retired legacy models/meshes
    for rel_path in model_fallbacks:
        payload, status = _build_missing_model_fallback(rel_path, pub_index, generic_bin)
        stats[status] = stats.get(status, 0) + 1
        new_pub_entries.append((rel_path, payload))

    # Fallbacks for retired legacy textures/.bars
    for rel_path in tex_fallbacks:
        payload, status = _build_missing_texture_fallback(rel_path, astc_index, max_dim)
        stats[status] = stats.get(status, 0) + 1
        new_tex_entries.append((rel_path, payload))

    # Clean-room silent MP3s for the 19 legacy audio tracks
    silent_mp3 = build_silent_mp3()
    for rel_path in sound_targets:
        stats["silent_mp3"] = stats.get("silent_mp3", 0) + 1
        new_pub_entries.append((rel_path, silent_mp3))

    print(f"[3/5] Packing FMASZ3-compressed .bin DataPush packs ({time.monotonic() - t0:.1f}s)...")
    output_dir.mkdir(parents=True, exist_ok=True)

    pub_pack_name = "datapush_dlc_extra.txt" if append_extra else "datapush_dlc_models.txt"
    tex_pack_name = "datapush_dlc_extra_sku_texture_pvrtc.txt" if append_extra else "datapush_dlc_sku_texture_pvrtc.txt"

    for list_name, entries in ((pub_pack_name, new_pub_entries), (tex_pack_name, new_tex_entries)):
        if not entries:
            continue
        al, list_txt, pack_bin = build_datapush_pack(list_name, entries, compress=compress)
        pack_filename = f"{al.md5.hex()}.bin"
        (output_dir / pack_filename).write_bytes(pack_bin)
        (output_dir / list_name).write_bytes(list_txt)

        raw_total = sum(a.uncompressed_size for a in al.assets)
        comp_total = sum(a.compressed_size for a in al.assets)
        asset_lists.append(al)
        pack_summaries.append(
            {
                "name": list_name,
                "pack_filename": pack_filename,
                "pack_md5": al.md5.hex(),
                "asset_count": len(al.assets),
                "uncompressed_bytes": raw_total,
                "compressed_bytes": comp_total,
                "pack_bytes": len(pack_bin),
                "reused_existing": False,
            }
        )
        print(
            f"      Wrote {pack_filename} ({list_name}): {len(al.assets):,} assets, "
            f"{raw_total / (1024*1024):.2f} MiB raw -> {len(pack_bin) / (1024*1024):.2f} MiB packed"
        )

    print(f"[4/5] Building SBIN v3 manifest_400 (data_push_id={data_push_id})...")
    manifest_bytes = build_datapush_manifest_sb(asset_lists, data_push_id=data_push_id)
    (output_dir / "manifest_400").write_bytes(manifest_bytes)
    total_assets_in_manifest = sum(len(al.assets) for al in asset_lists)
    print(f"      Wrote manifest_400 ({len(manifest_bytes):,} bytes, {len(asset_lists)} packs, {total_assets_in_manifest:,} total assets)")

    print("[5/5] Verifying every .bin pack entry (header hash, size, MD5)...")
    verify_errors: list[str] = []
    for summary in pack_summaries:
        list_path = output_dir / summary["name"]
        pack_path = output_dir / summary["pack_filename"]
        parsed = parse_asset_list_bytes(list_path.read_bytes(), name=summary["name"])
        errs = verify_pack_file(parsed, pack_path)
        verify_errors.extend(errs)
        print(f"      Verified {summary['pack_filename']}: {len(errs)} error(s)")

    elapsed = time.monotonic() - t0
    report = {
        "elapsed_seconds": round(elapsed, 2),
        "data_push_id": data_push_id,
        "append_extra": append_extra,
        "total_manifest_assets": total_assets_in_manifest,
        "manifest_400_bytes": len(manifest_bytes),
        "packs": pack_summaries,
        "new_conversion_stats": stats,
        "conversion_errors_count": len(errors),
        "verify_errors_count": len(verify_errors),
        "conversion_errors_sample": errors[:25],
    }
    (output_dir / "conversion_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nDone in {elapsed:.1f}s! Manifest covers {total_assets_in_manifest:,} assets across {len(asset_lists)} packs, "
        f"errors={len(errors)}, verify_errors={len(verify_errors)}."
    )
    if verify_errors or errors:
        raise RuntimeError(f"Conversion/verify errors: conv={errors[:5]}, verify={verify_errors[:5]}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Sims FreePlay assets into 100% v5.26.1 DataPush packs.")
    parser.add_argument("--source-dir", type=Path, default=_REPO_ROOT / "assets" / "data-rip")
    parser.add_argument("--asset-lists-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--data-push-id", type=int, default=2)
    parser.add_argument("--max-dim", type=int, default=256)
    parser.add_argument("--map-max-dim", type=int, default=512)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--no-compress", action="store_true")
    parser.add_argument(
        "--append-extra",
        action="store_true",
        help="Keep existing models/textures packs untouched and append compact extra packs for remaining paths",
    )
    args = parser.parse_args()

    run_conversion(
        source_dir=args.source_dir,
        asset_lists_dir=args.asset_lists_dir,
        output_dir=args.output_dir,
        data_push_id=args.data_push_id,
        max_dim=args.max_dim,
        map_max_dim=args.map_max_dim,
        compress=not args.no_compress,
        workers=args.workers,
        append_extra=args.append_extra,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
