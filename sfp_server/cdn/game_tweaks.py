"""Clean-room server-driven game tuning & Online Store Specials unlockers (SBIN v3).

Modifies DataPush-overridable `/published/data/*.sb` files cleanly in-place with
full `SBIN v3` chunk FNV-1 CRC recalculation and integrity validation:
  - `tweaks.sb`: baby/egg timers, XP multiplier, daily rewards, cupcake cost, move speeds, camera zoom/pitch
  - `construction_pricing.sb`: room/pool/patio/basement remodel refund percentage (up to 100%)
  - `vip.sb`: VIP points scaling for levels 1..15 (`vip_levels` inline array)
  - `dynamic_sales.sb`, `sales_modifications.sb`, `timed_events_mtx.sb`: unlocks Specials Tab Online Store bundles
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
from pathlib import Path
from typing import Any

from sfp_server.cdn.backport import SbinDoc
from sfp_server.cdn.homestore_opt import validate_v3_sbin_integrity
from sfp_server.cdn.pack import (
    build_datapush_pack,
    decompress_fmasz3,
    parse_asset_list_bytes,
    verify_pack_file,
)
from sfp_server.cdn.sbin import (
    _rebuild_sbin_with_patched_data,
    build_datapush_manifest_sb,
    disable_sbin_killswitches,
    shift_sbin_event_dates,
)

BASE_TWEAK_FILES: tuple[str, ...] = (
    "tweaks.sb",
    "construction_pricing.sb",
    "vip.sb",
    "dynamic_sales.sb",
    "sales_modifications.sb",
    "timed_events_mtx.sb",
)

GAME_TWEAK_PRESETS: dict[str, dict[str, Any]] = {
    "classic": {
        "preset": "classic",
        "baby_time_sec": 86400,
        "egg_time_sec": 86400,
        "xp_multiplier": 1.0,
        "daily_reward_pct": 0.005,
        "cupcake_lp_cost": 5,
        "move_speed_multiplier": 1.0,
        "camera_unlock": False,
        "refund_percent": 50,
        "vip_points_scale": 1.0,
        "unlock_specials_store": True,
    },
    "fast_fun": {
        "preset": "fast_fun",
        "baby_time_sec": 900,
        "egg_time_sec": 900,
        "xp_multiplier": 2.0,
        "daily_reward_pct": 0.02,
        "cupcake_lp_cost": 1,
        "move_speed_multiplier": 1.3,
        "camera_unlock": True,
        "refund_percent": 100,
        "vip_points_scale": 0.15,
        "unlock_specials_store": True,
    },
    "sandbox": {
        "preset": "sandbox",
        "baby_time_sec": 60,
        "egg_time_sec": 60,
        "xp_multiplier": 4.0,
        "daily_reward_pct": 0.05,
        "cupcake_lp_cost": 0,
        "move_speed_multiplier": 1.6,
        "camera_unlock": True,
        "refund_percent": 100,
        "vip_points_scale": 0.05,
        "unlock_specials_store": True,
    },
}

DEFAULT_TWEAKS_CONFIG: dict[str, Any] = dict(GAME_TWEAK_PRESETS["fast_fun"])


def normalize_tweaks_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Clamp and normalize a game tweaks configuration dict."""
    base = dict(DEFAULT_TWEAKS_CONFIG)
    if isinstance(raw, dict):
        preset_name = str(raw.get("preset") or "").strip().lower()
        if preset_name in GAME_TWEAK_PRESETS and len(raw) == 1:
            return dict(GAME_TWEAK_PRESETS[preset_name])
        if preset_name in GAME_TWEAK_PRESETS:
            base = dict(GAME_TWEAK_PRESETS[preset_name])
        if "preset" in raw:
            base["preset"] = preset_name or "custom"
        for k, lo, hi, cast in (
            ("baby_time_sec", 30, 86400, int),
            ("egg_time_sec", 30, 86400, int),
            ("xp_multiplier", 0.5, 10.0, float),
            ("daily_reward_pct", 0.001, 0.25, float),
            ("cupcake_lp_cost", 0, 20, int),
            ("move_speed_multiplier", 0.5, 3.0, float),
            ("refund_percent", 10, 100, int),
            ("vip_points_scale", 0.01, 2.0, float),
        ):
            if k in raw and raw[k] is not None:
                val = cast(raw[k])
                base[k] = max(lo, min(hi, val))
        if "camera_unlock" in raw and raw["camera_unlock"] is not None:
            base["camera_unlock"] = bool(raw["camera_unlock"])
        if "unlock_specials_store" in raw and raw["unlock_specials_store"] is not None:
            base["unlock_specials_store"] = bool(raw["unlock_specials_store"])
    return base


def _iter_ot1_key_positions(doc: SbinDoc, oid: int = 0) -> dict[str, tuple[int, int]]:
    """Return `{key: (ftype, abs_val_offset)}` for `ot == 1` table `oid`."""
    off, ot, nxt = doc.obj_bounds(oid)
    if ot != 1 or off + 4 > nxt:
        raise ValueError(f"Object {oid} is not a valid ot==1 table")
    fc, _osz = struct.unpack_from("<HH", doc.data, off)
    pos = 4
    out: dict[str, tuple[int, int]] = {}
    sizes = {1: 1, 2: 1, 3: 2, 4: 2, 5: 4, 6: 4, 7: 8, 8: 8, 9: 1, 10: 4, 13: 2, 15: 4, 20: 2}
    for _ in range(fc):
        if off + pos + 8 > nxt:
            break
        k_idx, ft, voff, _fe = struct.unpack_from("<HHHH", doc.data, off + pos)
        sz = sizes.get(ft, 4)
        if voff < pos + 8 or off + voff + sz > nxt:
            break
        key = doc.strs[k_idx] if k_idx < len(doc.strs) else ""
        if key:
            out[key] = (ft, off + voff)
        pos = (voff + sz + 1) & ~1
    return out


def patch_tweaks_sb(raw_v3: bytes, cfg: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    """Patch `tweaks.sb` gameplay, camera, movement, and XP/reward scalars in-place."""
    c = normalize_tweaks_config(cfg)
    doc = SbinDoc(raw_v3)
    fields = _iter_ot1_key_positions(doc, 0)
    data = bytearray(doc.data)
    changed: dict[str, Any] = {}

    def _set_num(key: str, val: int | float) -> None:
        if key not in fields:
            return
        ft, abs_off = fields[key]
        if ft == 5:
            struct.pack_into("<i", data, abs_off, int(round(val)))
            changed[key] = int(round(val))
        elif ft == 10:
            struct.pack_into("<f", data, abs_off, float(val))
            changed[key] = round(float(val), 4)

    _set_num("BABY_BUILDING_TIME", int(c["baby_time_sec"]))
    _set_num("EGG_INCUBATION_TIME", int(c["egg_time_sec"]))
    _set_num("XP_DEFAULT_FACTOR", float(c["xp_multiplier"]))
    _set_num("PLATINUM_MOOD_ACTION_XP_MODIFIER", 1.5 * float(c["xp_multiplier"]))
    _set_num("DAILY_REWARD_PERCENTAGE", float(c["daily_reward_pct"]))
    _set_num("CUPCAKE_LIFEPOINTS_COST", int(c["cupcake_lp_cost"]))

    spd = float(c["move_speed_multiplier"])
    if abs(spd - 1.0) > 1e-4:
        for k in (
            "MOVE_SPEED_WALK",
            "MOVE_SPEED_RUN",
            "MOVE_SPEED_TODDLER_WALK",
            "MOVE_TEEN_SPEED_MALE_WALK",
            "MOVE_TEEN_SPEED_FEMALE_WALK",
            "MOVE_SPEED_DOG_WALK",
            "MOVE_SPEED_DOG_TROT",
            "MOVE_SPEED_CAT_WALK",
            "MOVE_SPEED_CAT_TROT",
        ):
            if k in fields and fields[k][0] == 10:
                cur = struct.unpack_from("<f", data, fields[k][1])[0]
                _set_num(k, cur * spd)

    if c["camera_unlock"]:
        _set_num("CAMERA_PITCH_MIN", -75.0)
        _set_num("CAMERA_PITCH_MAX", -5.0)
        _set_num("CAMERA_MIN_ZOOM_IPAD", 0.08)
        _set_num("CAMERA_MAX_ZOOM_IPAD", 1.25)
        _set_num("CAMERA_MIN_ZOOM_MAP_IPAD", 0.08)
        _set_num("CAMERA_MAX_ZOOM_MAP_IPAD", 0.95)
        _set_num("CAMERA_MIN_ZOOM_BUILD_MODE_IPHONE", 0.12)
        _set_num("CAMERA_MAX_ZOOM_BUILD_MODE_IPHONE", 1.15)
        _set_num("UI_SCROLL_FAST_FRICTION_MULTIPLIER", 0.55)

    out_bytes = _rebuild_sbin_with_patched_data(raw_v3, bytes(data))
    validate_v3_sbin_integrity("/published/data/tweaks.sb", out_bytes)
    return out_bytes, changed


def patch_construction_pricing_sb(raw_v3: bytes, refund_pct: int = 100) -> tuple[bytes, dict[str, int]]:
    """Patch room/pool/patio/basement remodel refund percentages in `construction_pricing.sb`."""
    pct = max(10, min(100, int(refund_pct)))
    doc = SbinDoc(raw_v3)
    fields = _iter_ot1_key_positions(doc, 0)
    data = bytearray(doc.data)
    changed: dict[str, int] = {}
    for k in (
        "room_refund_percent",
        "pool_refund_percent",
        "patio_refund_percent",
        "basement_refund_percent",
    ):
        if k in fields and fields[k][0] == 5:
            struct.pack_into("<i", data, fields[k][1], pct)
            changed[k] = pct
    out_bytes = _rebuild_sbin_with_patched_data(raw_v3, bytes(data))
    validate_v3_sbin_integrity("/published/data/construction_pricing.sb", out_bytes)
    return out_bytes, changed


def patch_vip_sb(raw_v3: bytes, points_scale: float = 0.15) -> tuple[bytes, dict[str, Any]]:
    """Scale `vip_points_required` thresholds in `vip.sb` so VIP tiers unlock with Playtime Store."""
    scale = max(0.01, min(2.0, float(points_scale)))
    doc = SbinDoc(raw_v3)
    arr_oid, _ = doc.find_root_array_oid("vip_levels")
    arr_off, arr_ot, arr_nxt = doc.obj_bounds(arr_oid)
    if arr_ot != 2:
        raise ValueError("vip_levels is not an array")
    et, cnt = struct.unpack_from("<II", doc.data, arr_off)
    si = et >> 16
    stride = (arr_nxt - (arr_off + 8)) // cnt if cnt else 36
    flds = {fn: fo for fn, _ft, fo, _fe in doc.structs[si][1]}
    lvl_fo = flds["level"]
    pts_fo = flds["vip_points_required"]

    data = bytearray(doc.data)
    scaled_rows: list[tuple[int, int]] = []
    for i in range(cnt):
        base = arr_off + 8 + i * stride
        lvl = struct.unpack_from("<i", data, base + lvl_fo)[0]
        pts = struct.unpack_from("<i", data, base + pts_fo)[0]
        if lvl > 0 and pts > 0:
            new_pts = max(1, int(round(pts * scale)))
            struct.pack_into("<i", data, base + pts_fo, new_pts)
            scaled_rows.append((lvl, new_pts))

    out_bytes = _rebuild_sbin_with_patched_data(raw_v3, bytes(data))
    validate_v3_sbin_integrity("/published/data/vip.sb", out_bytes)
    return out_bytes, {"scale": scale, "vip_levels": scaled_rows}


def patch_specials_store_sb(
    raw_v3: bytes,
    *,
    filename: str = "specials.sb",
    start_year: int = 2025,
    end_year: int = 2035,
) -> tuple[bytes, int]:
    """Activate Specials Tab Online Store bundles by keeping `DateRange` / `Date` active."""
    cur, ks_n = disable_sbin_killswitches(raw_v3)
    doc = SbinDoc(cur)
    dr_sis = {i for i, (n, _) in enumerate(doc.structs) if n == "DateRange"}
    dt_sis = {i for i, (n, _) in enumerate(doc.structs) if n in ("Date", "DateTime")}
    data = bytearray(doc.data)
    patched_dates = 0

    for oid in range(len(doc.ohdr)):
        off, ot, _nxt = doc.obj_bounds(oid)
        if ot == 0 and off + 2 <= len(data):
            si = struct.unpack_from("<H", data, off)[0]
            if si in dr_sis:
                # DateRange: inline DateTime start_time at +0, ptr to DateTime end_time at +20
                y = struct.unpack_from("<i", data, off + 2)[0]
                if 2010 <= y <= 2030:
                    struct.pack_into("<i", data, off + 2, start_year)
                    patched_dates += 1
                end_oid = struct.unpack_from("<I", data, off + 2 + 20)[0]
                if end_oid != 0xFFFFFFFF and end_oid < len(doc.ohdr):
                    eoff, eot, _ = doc.obj_bounds(end_oid)
                    if eot == 0 and eoff + 6 <= len(data):
                        struct.pack_into("<i", data, eoff + 2, end_year)
                        patched_dates += 1
            else:
                for fn, ft, fo, fe in doc.structs[si][1]:
                    if ft == 0x10 and fe in dr_sis:
                        y = struct.unpack_from("<i", data, off + 2 + fo)[0]
                        if 2010 <= y <= 2030:
                            struct.pack_into("<i", data, off + 2 + fo, start_year)
                            patched_dates += 1
                        end_oid = struct.unpack_from("<I", data, off + 2 + fo + 20)[0]
                        if end_oid != 0xFFFFFFFF and end_oid < len(doc.ohdr):
                            eoff, eot, _ = doc.obj_bounds(end_oid)
                            if eot == 0 and eoff + 6 <= len(data):
                                struct.pack_into("<i", data, eoff + 2, end_year)
                                patched_dates += 1

    if patched_dates > 0:
        cur = _rebuild_sbin_with_patched_data(cur, bytes(data))
    if dt_sis:
        cur, shifted_dt = shift_sbin_event_dates(cur, year_delta=10, min_year=2012, max_year=2020)
        patched_dates += shifted_dt

    validate_v3_sbin_integrity(f"/published/data/{filename}", cur)
    return cur, patched_dates + ks_n


def _unpack_pack_map(list_path: Path, output_dir: Path) -> dict[str, bytes]:
    manifest = parse_asset_list_bytes(list_path.read_bytes(), name=list_path.name)
    pack_path = output_dir / manifest.pack_filename
    out: dict[str, bytes] = {}
    with pack_path.open("rb") as fh:
        for entry in manifest.entries:
            fh.seek(entry.pack_offset + 8)
            out[entry.path] = decompress_fmasz3(fh.read(entry.compressed_size))
    return out


def _read_manifest_meta(manifest_path: Path) -> tuple[int, list[str]]:
    doc = SbinDoc(manifest_path.read_bytes())
    root_tbl = dict((k, v) for k, _, _, v in doc.read_ot1_table(0))
    cur_id = int(root_tbl.get("data_push_id", 1))
    arr_oid, _ = doc.find_root_array_oid("asset_lists")
    off, _ot, nxt = doc.obj_bounds(arr_oid)
    et, cnt = struct.unpack_from("<II", doc.data, off)
    si = et >> 16
    stride = (nxt - (off + 8)) // cnt
    names = [str(doc.read_fields_at(si, off + 8 + i * stride)["name"]) for i in range(cnt)]
    return cur_id, names


def apply_game_tweaks_to_datapush(
    output_dir: Path,
    base_sbins: dict[str, bytes],
    cfg: dict[str, Any],
    *,
    data_push_id: int = 0,
) -> dict[str, Any]:
    """Patch tweaks/pricing/vip/specials SBINs into `datapush_dlc_events.txt` & bump `manifest_400`."""
    norm_cfg = normalize_tweaks_config(cfg)
    manifest_path = output_dir / "manifest_400"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest_400 in {output_dir}")

    old_push_id, list_names = _read_manifest_meta(manifest_path)
    new_push_id = data_push_id if data_push_id > 0 else (old_push_id + 1)

    events_list_path = output_dir / "datapush_dlc_events.txt"
    old_events_manifest = parse_asset_list_bytes(events_list_path.read_bytes(), name="datapush_dlc_events.txt")
    old_events_bin = (output_dir / old_events_manifest.pack_filename).resolve()

    events_map = _unpack_pack_map(events_list_path, output_dir)

    summary: dict[str, Any] = {"config": norm_cfg, "files_patched": {}}
    tweaks_bytes, ch_tweaks = patch_tweaks_sb(base_sbins["tweaks.sb"], norm_cfg)
    events_map["/published/data/tweaks.sb"] = tweaks_bytes
    summary["files_patched"]["tweaks.sb"] = ch_tweaks

    pricing_bytes, ch_pricing = patch_construction_pricing_sb(
        base_sbins["construction_pricing.sb"], refund_pct=int(norm_cfg["refund_percent"])
    )
    events_map["/published/data/construction_pricing.sb"] = pricing_bytes
    summary["files_patched"]["construction_pricing.sb"] = ch_pricing

    vip_bytes, ch_vip = patch_vip_sb(base_sbins["vip.sb"], points_scale=float(norm_cfg["vip_points_scale"]))
    events_map["/published/data/vip.sb"] = vip_bytes
    summary["files_patched"]["vip.sb"] = ch_vip

    if norm_cfg["unlock_specials_store"]:
        for fn in ("dynamic_sales.sb", "sales_modifications.sb", "timed_events_mtx.sb"):
            patched_sb, count = patch_specials_store_sb(base_sbins[fn], filename=fn)
            events_map[f"/published/data/{fn}"] = patched_sb
            summary["files_patched"][fn] = {"dates_or_ks_updated": count}
    else:
        for fn in ("dynamic_sales.sb", "sales_modifications.sb", "timed_events_mtx.sb"):
            events_map.pop(f"/published/data/{fn}", None)

    new_events_al, new_events_txt, new_events_bin = build_datapush_pack(
        "datapush_dlc_events.txt", sorted(events_map.items()), compress=True
    )
    new_events_bin_path = (output_dir / f"{new_events_al.md5.hex()}.bin").resolve()
    new_events_bin_path.write_bytes(new_events_bin)
    events_list_path.write_bytes(new_events_txt)

    # Rebuild manifest_400 reusing all other packs as-is
    from tools.convert_dlc_assets import _load_existing_datapush_pack

    all_asset_lists = []
    for ln in list_names:
        if ln == "datapush_dlc_events.txt":
            all_asset_lists.append(new_events_al)
        else:
            al, _cov = _load_existing_datapush_pack(output_dir / ln, output_dir)
            all_asset_lists.append(al)

    manifest_bytes = build_datapush_manifest_sb(all_asset_lists, data_push_id=new_push_id)
    manifest_path.write_bytes(manifest_bytes)

    errs = verify_pack_file(parse_asset_list_bytes(new_events_txt, name="datapush_dlc_events.txt"), new_events_bin_path)
    if errs:
        raise RuntimeError(f"datapush_dlc_events.txt verification failed: {errs[:3]}")

    if old_events_bin != new_events_bin_path and old_events_bin.exists():
        old_events_bin.unlink()

    summary.update(
        {
            "old_data_push_id": old_push_id,
            "new_data_push_id": new_push_id,
            "events_pack_filename": new_events_bin_path.name,
            "events_pack_assets": len(new_events_al.assets),
            "events_pack_bytes": len(new_events_bin),
            "manifest_400_md5": hashlib.md5(manifest_bytes).hexdigest(),
        }
    )
    (output_dir / "game_tweaks_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
