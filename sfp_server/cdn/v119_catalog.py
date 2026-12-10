"""Read-only indexer for Sims FreePlay v119.0.286149 (iOS) exported assets & Architect house blueprints."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

from sfp_server.cdn.backport import SbinDoc, _read_v119_object_map
from sfp_server.cdn.pack import decompress_fmasz3, parse_asset_list_bytes


def load_active_object_ids(fm_dir: Path) -> set[str]:
    """Read active `ObjectType` IDs from `/published/data/objects.sb` inside `datapush_dlc_events.txt`."""
    events_txt = fm_dir / "datapush_dlc_events.txt"
    if not events_txt.is_file():
        return set()
    m = parse_asset_list_bytes(events_txt.read_bytes(), name=events_txt.name)
    bin_path = fm_dir / m.pack_filename
    if not bin_path.is_file():
        return set()
    with bin_path.open("rb") as fh:
        for e in m.entries:
            if e.path.lower() == "/published/data/objects.sb":
                fh.seek(e.pack_offset + 8)
                obj_sb = decompress_fmasz3(fh.read(e.compressed_size))
                return set(_read_v119_object_map(SbinDoc(obj_sb)).keys())
    return set()


def parse_v119_house_templates(
    house_templates_bytes: bytes,
    active_object_ids: set[str],
    *,
    top_n: int = 50,
) -> dict[str, Any]:
    """Index all `HouseInfo`/`House4` templates in `house_templates.sb` & rank compatibility."""
    ht = SbinDoc(house_templates_bytes)
    rows = ht.read_inline_array("houses")

    room_si = ht.struct_idx_by_name.get("Room3") or ht.struct_idx_by_name.get("Room2") or ht.struct_idx_by_name.get("Room")
    floor_fo = None
    if room_si is not None:
        floor_fo = next((fo for fn, _ft, fo, _fe in ht.structs[room_si][1] if fn == "floor"), None)

    entries: list[dict[str, Any]] = []
    fully_compatible = 0
    high_compat = 0

    for idx, row in enumerate(rows):
        hid = str(row.get("houseid") or row.get("templateid") or f"TEMPLATE_{idx}")
        tname = hid.replace("HOUSE_", "").replace("_", " ").strip().title()

        lot_w = 0
        lot_h = 0
        floors = 1
        ex_oid = int(row.get("extra", 0xFFFFFFFF))
        if ex_oid != 0xFFFFFFFF and ex_oid < len(ht.ohdr):
            try:
                ex_map = {k: v for k, _ft, _fe, v in ht.read_ot1_table(ex_oid)}
                lot_w = int(ex_map.get("lot_width", 0) or 0)
                lot_h = int(ex_map.get("lot_height", 0) or 0)
                if ex_map.get("floors"):
                    floors = max(1, int(ex_map["floors"]))
            except Exception:
                pass

        room_cnt = 0
        ro_oid = int(row.get("rooms", 0xFFFFFFFF))
        if ro_oid != 0xFFFFFFFF and ro_oid < len(ht.ohdr):
            r_off, r_ot, r_nxt = ht.obj_bounds(ro_oid)
            if r_ot == 2 and r_off + 8 <= r_nxt:
                _et, room_cnt = struct.unpack_from("<II", ht.data, r_off)
                if room_cnt > 0 and floor_fo is not None:
                    r_stride = (r_nxt - (r_off + 8)) // room_cnt
                    if r_stride >= floor_fo + 2:
                        max_fl = 0
                        for ri in range(room_cnt):
                            fl = struct.unpack_from("<H", ht.data, r_off + 8 + ri * r_stride + floor_fo)[0]
                            if fl > max_fl:
                                max_fl = fl
                        floors = max(floors, max_fl + 1)

        obj_oid = int(row.get("objects", 0xFFFFFFFF))
        obj_oids = ht.read_obj_ref_array_oids(obj_oid) if (obj_oid != 0xFFFFFFFF and obj_oid < len(ht.ohdr)) else []
        total_objs = len(obj_oids)
        matched_objs = 0
        if active_object_ids and total_objs > 0:
            for oid in obj_oids:
                o_off, o_ot, _ = ht.obj_bounds(oid)
                if o_ot == 0:
                    _sn, orec = ht.read_struct_at(o_off)
                    if str(orec.get("type", "")) in active_object_ids:
                        matched_objs += 1
            compat_pct = round(100.0 * matched_objs / total_objs, 1)
        elif total_objs == 0:
            compat_pct = 100.0
        else:
            compat_pct = 0.0

        if compat_pct >= 99.9:
            fully_compatible += 1
        if compat_pct >= 85.0:
            high_compat += 1

        entries.append(
            {
                "id": hid,
                "name": tname,
                "lot_width": lot_w,
                "lot_height": lot_h,
                "floors": floors,
                "rooms": int(room_cnt),
                "objects": total_objs,
                "matched_objects": matched_objs,
                "compatibility_pct": compat_pct,
            }
        )

    ranked = sorted(
        (e for e in entries if e["rooms"] > 0 and e["objects"] >= 10),
        key=lambda e: (-e["compatibility_pct"], -e["objects"], e["id"]),
    )
    if len(ranked) < top_n:
        seen = {e["id"] for e in ranked}
        for e in sorted(entries, key=lambda e: (-e["compatibility_pct"], -e["objects"], e["id"])):
            if e["id"] not in seen:
                ranked.append(e)
                seen.add(e["id"])
            if len(ranked) >= top_n:
                break

    return {
        "total_templates": len(rows),
        "fully_compatible": fully_compatible,
        "high_compatibility_85plus": high_compat,
        "top_templates": ranked[:top_n],
    }


def build_v119_export_catalog(
    *,
    fm_dir: Path,
    v119_ios_app: Path,
    music_dir: Path,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Build unified summary JSON for v119 iOS decrypted IPA exports & write `v119_ios_export_catalog.json`."""
    report_path = fm_dir / "backport_v119_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    backported = report.get("backported") if isinstance(report.get("backported"), dict) else {}

    active_ids = load_active_object_ids(fm_dir)
    ht_path = v119_ios_app / "published" / "data" / "house_templates" / "house_templates.sb"
    if ht_path.is_file():
        houses = parse_v119_house_templates(ht_path.read_bytes(), active_ids, top_n=50)
    else:
        houses = {"total_templates": 0, "fully_compatible": 0, "high_compatibility_85plus": 0, "top_templates": []}

    music_tracks = sorted(
        p.name for p in music_dir.iterdir() if p.is_file() and p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac")
    ) if music_dir.is_dir() else []

    audio_txt = fm_dir / "datapush_dlc_v119_audio.txt"
    audio_banks = len(parse_asset_list_bytes(audio_txt.read_bytes(), name=audio_txt.name).entries) if audio_txt.is_file() else 0

    catalog = {
        "ok": True,
        "source_version": "119.0.286149 (iOS)",
        "data_push_id": int(report.get("data_push_id", 0) or 0),
        "total_manifest_assets": int(report.get("total_manifest_assets", 0) or 0),
        "audio": {
            "new_music_tracks": len(music_tracks),
            "sample_tracks": music_tracks[:12],
            "fmod_soundbanks": audio_banks,
            "ambient_sounds_added": int(backported.get("ambient_sounds_added", 0) or 0),
        },
        "catalog": {
            "active_object_ids": len(active_ids),
            "objects_added": int(backported.get("objects_added", 0) or 0),
            "surfaces_added": int(backported.get("surfaces_added", 0) or 0),
            "cas_items_added": int(backported.get("cas_items_added", 0) or 0),
            "cas_bars_packed": int(backported.get("cas_bars_packed", 0) or 0),
            "cas_by_parttype": backported.get("cas_by_parttype", {}),
            "objects_by_category": backported.get("objects_by_category", {}),
        },
        "architect_houses": houses,
    }
    dest = out_path or (fm_dir / "v119_ios_export_catalog.json")
    dest.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    return catalog


def load_v119_export_catalog(fm_dir: Path) -> dict[str, Any]:
    """Load cached `v119_ios_export_catalog.json`, or return empty defaults if not generated."""
    path = fm_dir / "v119_ios_export_catalog.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "ok": True,
        "source_version": "119.0.286149 (iOS)",
        "data_push_id": 0,
        "total_manifest_assets": 0,
        "audio": {"new_music_tracks": 0, "sample_tracks": [], "fmod_soundbanks": 0, "ambient_sounds_added": 0},
        "catalog": {"active_object_ids": 0, "objects_added": 0, "surfaces_added": 0, "cas_items_added": 0, "cas_bars_packed": 0},
        "architect_houses": {"total_templates": 0, "fully_compatible": 0, "high_compatibility_85plus": 0, "top_templates": []},
    }
