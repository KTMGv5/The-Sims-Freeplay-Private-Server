"""Clean-room Home Store catalog curation and SBIN v3 optimization helpers.

Keeps every backported Surface and ObjectType registered in `surfaces.sb` and
`objects.sb` (preserving 100% savegame compatibility) while hiding repetitive
recolor variants from the Home Store UI:
  - Surfaces (`SurfaceData::GetForCategory` @ `0x24d1f8`): `abstract = 1`
  - Objects (`ExcludeFromHomeStore` @ `0x1dbf80` / `0x1e6aa4`): `flags |= (1 << 27)`
"""

from __future__ import annotations

import re
import struct
from collections import Counter
from typing import Any

from sfp_server.cdn.backport import MAX_U16_STRINGS, SbinDoc
from sfp_server.cdn.sbin import _rebuild_sbin_with_patched_data, fnv1_32

EXCLUDE_FROM_HOME_STORE_BIT = 27
EXCLUDE_FROM_HOME_STORE_MASK = 1 << EXCLUDE_FROM_HOME_STORE_BIT

DEFAULT_SURFACE_TYPE_CAPS: dict[str, int] = {
    "WallInterior": 110,
    "Floor": 90,
    "WallExterior": 60,
    "GuardRail": 45,
    "PatioPaving": 35,
    "Roof": 15,
    "PoolPaving": 20,
    "PoolInterior": 20,
}

_COLOR_AND_INDEX_TOKENS = frozenset(
    {
        "WHITE",
        "BLACK",
        "RED",
        "BLUE",
        "GREEN",
        "BROWN",
        "GREY",
        "GRAY",
        "PINK",
        "YELLOW",
        "ORANGE",
        "PURPLE",
        "BEIGE",
        "CREAM",
        "GOLD",
        "SILVER",
        "DARK",
        "LIGHT",
        "WOOD",
        "PINE",
        "OAK",
        "WALNUT",
        "TEAL",
        "NAVY",
        "TAN",
        "MAHOGANY",
        "CHERRY",
        "MAPLE",
        "ASH",
        "BIRCH",
        "EBONY",
        "IVORY",
        "BRASS",
        "COPPER",
        "BRONZE",
        "CHROME",
        "STONE",
        "BRICK",
        "PLASTER",
        "MARBLE",
        "TILE",
        "PASTEL",
        "BRIGHT",
        "PALE",
        "DEEP",
        "WARM",
        "COOL",
        "ALT",
        "VAR",
        "VARIANT",
        "A",
        "B",
        "C",
        "D",
        "E",
        "F",
    }
)

_TRAILING_NUM_RE = re.compile(r"^\d+$")
_SHORT_IDX_RE = re.compile(r"^(?:V|C|CLR|COL|T)?\d{1,3}[A-Z]?$")
_MESH_EXT_RE = re.compile(r"\.m3g$", re.IGNORECASE)


def validate_v3_sbin_integrity(name: str, raw: bytes) -> dict[str, int]:
    """Verify SBIN v3 version, chunk FNV-1 CRCs, ascending OHDR, ARMv7 alignment, & string cap."""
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
            raise ValueError(f"{name}: ARMv7 misalignment on ot==0 oid={oid} off={off}")
        if ot in (1, 2) and (off % 4) != 0:
            raise ValueError(f"{name}: ARMv7 misalignment on ot=={ot} oid={oid} off={off}")
        prev_off = off

    return {
        "bytes": len(raw),
        "strings": len(doc.strs),
        "objects": len(doc.ohdr),
    }


def normalize_style_stem(item_id: str) -> str:
    """Group color/numeric recolor variants of the same style into one stem."""
    s = _MESH_EXT_RE.sub("", item_id.strip()).upper()
    for prefix in ("OBJECT_", "SURFACE_", "WALL_EXTERIOR_", "WALL_", "FLOOR_", "ROOF_", "PATIO_"):
        if s.startswith(prefix):
            s = s[len(prefix) :]
            break
    tokens = [t for t in s.split("_") if t]
    while len(tokens) > 1:
        last = tokens[-1]
        if last in _COLOR_AND_INDEX_TOKENS or _TRAILING_NUM_RE.match(last) or _SHORT_IDX_RE.match(last):
            tokens.pop()
        else:
            break
    return "_".join(tokens) if tokens else s


def curate_backported_surfaces_v3(
    patched_surfaces_v3: bytes,
    stock_surfaces_v3: bytes,
    *,
    max_per_stem: int = 2,
    max_visible_per_type: dict[str, int] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Mark excess backported Surface rows `abstract = 1` in-place while preserving all rows."""
    stock_doc = SbinDoc(stock_surfaces_v3)
    stock_ids = {r["surfaceid"] for r in stock_doc.read_inline_array("surfaces")}

    doc = SbinDoc(patched_surfaces_v3)
    arr_oid, _ = doc.find_root_array_oid("surfaces")
    arr_off, arr_ot, arr_nxt = doc.obj_bounds(arr_oid)
    if arr_ot != 2:
        raise ValueError("surfaces root entry is not an array")
    et, cnt = struct.unpack_from("<II", doc.data, arr_off)
    si = et >> 16
    stride = (arr_nxt - (arr_off + 8)) // cnt if cnt else 40
    flds = {fn: (ft, fo) for fn, ft, fo, _fe in doc.structs[si][1]}
    sid_fo = flds["surfaceid"][1]
    type_fo = flds["type"][1]
    abs_fo = flds["abstract"][1]
    type_names = doc.enums.get("SurfaceType", [])

    type_caps = dict(DEFAULT_SURFACE_TYPE_CAPS)
    if max_visible_per_type:
        type_caps.update(max_visible_per_type)

    new_data = bytearray(doc.data)
    stem_counts: Counter[tuple[str, str]] = Counter()
    type_kept: Counter[str] = Counter()
    type_hidden: Counter[str] = Counter()

    stock_count = 0
    backported_total = 0
    visible_backported = 0
    hidden_backported = 0

    for i in range(cnt):
        base = arr_off + 8 + i * stride
        sid = doc.strs[struct.unpack_from("<H", new_data, base + sid_fo)[0]]
        if sid in stock_ids:
            stock_count += 1
            continue

        backported_total += 1
        t_idx = struct.unpack_from("<I", new_data, base + type_fo)[0]
        t_name = type_names[t_idx] if t_idx < len(type_names) else f"Type_{t_idx}"
        stem = normalize_style_stem(sid)
        stem_key = (t_name, stem)
        cap = type_caps.get(t_name, 50)

        if stem_counts[stem_key] < max_per_stem and type_kept[t_name] < cap:
            stem_counts[stem_key] += 1
            type_kept[t_name] += 1
            visible_backported += 1
            new_data[base + abs_fo] = 0
        else:
            type_hidden[t_name] += 1
            hidden_backported += 1
            new_data[base + abs_fo] = 1

    out_bytes = _rebuild_sbin_with_patched_data(patched_surfaces_v3, bytes(new_data))
    validate_v3_sbin_integrity("/published/data/surfaces.sb", out_bytes)
    report = {
        "total_rows": cnt,
        "stock_rows": stock_count,
        "backported_total": backported_total,
        "backported_visible": visible_backported,
        "backported_hidden": hidden_backported,
        "visible_by_type": dict(type_kept),
        "hidden_by_type": dict(type_hidden),
    }
    return out_bytes, report


def curate_backported_objects_v3(
    patched_objects_v3: bytes,
    stock_objects_v3: bytes,
    *,
    max_per_stem: int = 2,
    max_visible_per_cat: int = 75,
) -> tuple[bytes, dict[str, Any]]:
    """Set `ExcludeFromHomeStore` (`flags |= 1<<27`) on excess backported ObjectType rows in-place."""
    stock_doc = SbinDoc(stock_objects_v3)
    stock_si = stock_doc.struct_idx_by_name["ObjectType"]
    stock_tid_fo = next(fo for fn, _ft, fo, _fe in stock_doc.structs[stock_si][1] if fn == "typeid")
    stock_arr_oid, _ = stock_doc.find_root_array_oid("object_types")
    stock_ids: set[str] = set()
    for oid in stock_doc.read_obj_ref_array_oids(stock_arr_oid):
        off, _ot, _nxt = stock_doc.obj_bounds(oid)
        tid = stock_doc.strs[struct.unpack_from("<H", stock_doc.data, off + 2 + stock_tid_fo)[0]]
        stock_ids.add(tid)

    doc = SbinDoc(patched_objects_v3)
    obj_si = doc.struct_idx_by_name["ObjectType"]
    flds = {fn: (ft, fo) for fn, ft, fo, _fe in doc.structs[obj_si][1]}
    tid_fo = flds["typeid"][1]
    cat_fo = flds["buy_category"][1]
    mesh_fo = flds["mesh"][1]
    flags_fo = flds["flags"][1]

    obj_flags_enum = doc.enums.get("ObjectFlags", [])
    if "ExcludeFromHomeStore" in obj_flags_enum:
        exclude_mask = 1 << obj_flags_enum.index("ExcludeFromHomeStore")
    else:
        exclude_mask = EXCLUDE_FROM_HOME_STORE_MASK

    cat_names = doc.enums.get("BuyCategory", [])
    disabled_bit = cat_names.index("Disabled") if "Disabled" in cat_names else -1

    def _primary_category(mask: int) -> str:
        for b_idx, cname in enumerate(cat_names):
            if b_idx != disabled_bit and (mask & (1 << b_idx)):
                return cname
        return "Other"

    arr_oid, _ = doc.find_root_array_oid("object_types")
    all_oids = doc.read_obj_ref_array_oids(arr_oid)

    new_data = bytearray(doc.data)
    stem_counts: Counter[tuple[str, str]] = Counter()
    cat_kept: Counter[str] = Counter()
    cat_hidden: Counter[str] = Counter()

    stock_count = 0
    backported_total = 0
    visible_backported = 0
    hidden_backported = 0

    for oid in all_oids:
        off, ot, _nxt = doc.obj_bounds(oid)
        if ot != 0:
            continue
        base = off + 2
        tid = doc.strs[struct.unpack_from("<H", new_data, base + tid_fo)[0]]
        if tid in stock_ids:
            stock_count += 1
            continue

        backported_total += 1
        cat_mask = struct.unpack_from("<I", new_data, base + cat_fo)[0]
        cat_name = _primary_category(cat_mask)
        mesh_name = doc.strs[struct.unpack_from("<H", new_data, base + mesh_fo)[0]]
        stem = normalize_style_stem(mesh_name or tid)
        stem_key = (cat_name, stem)

        cur_flags = struct.unpack_from("<I", new_data, base + flags_fo)[0]
        if stem_counts[stem_key] < max_per_stem and cat_kept[cat_name] < max_visible_per_cat:
            stem_counts[stem_key] += 1
            cat_kept[cat_name] += 1
            visible_backported += 1
            new_flags = cur_flags & ~exclude_mask
        else:
            cat_hidden[cat_name] += 1
            hidden_backported += 1
            new_flags = cur_flags | exclude_mask
        struct.pack_into("<I", new_data, base + flags_fo, new_flags)

    out_bytes = _rebuild_sbin_with_patched_data(patched_objects_v3, bytes(new_data))
    validate_v3_sbin_integrity("/published/data/objects.sb", out_bytes)
    report = {
        "total_rows": len(all_oids),
        "stock_rows": stock_count,
        "backported_total": backported_total,
        "backported_visible": visible_backported,
        "backported_hidden": hidden_backported,
        "visible_by_category": dict(cat_kept),
        "hidden_by_category": dict(cat_hidden),
        "exclude_mask": f"0x{exclude_mask:08x}",
    }
    return out_bytes, report
