"""Clean-room unit tests for v119 -> v5.26.1 SBIN v3 mergers, bitmasks, & M3G refs."""

from __future__ import annotations

import struct
import zlib

import pytest

from sfp_server.cdn.backport import (
    MAX_U16_STRINGS,
    SbinDoc,
    _pick_with_pins,
    _read_v119_texture_overrides,
    extract_m3g_texture_refs,
    merge_objects_economy_v3,
    merge_objects_v3,
    merge_strings_v3,
    merge_surfaces_v3,
    remap_enum_bitmask,
)
from sfp_server.cdn.sbin import (
    SBIN_V4_UNCOMPRESSED_BARG_PREFIX,
    patch_sbin_community_event_buildables,
    serialize_sbin,
)
from sfp_server.cdn.converter import convert_texturepack_v4_to_v3, extract_v3_texturepack_sprite
from sfp_server.cdn.homestore_opt import validate_v3_sbin_integrity


def _encode_str_table(strings: list[str]) -> tuple[bytes, bytes]:
    cdat = bytearray()
    chdr = bytearray()
    for s in strings:
        raw = s.encode("utf-8")
        off = len(cdat)
        cdat.extend(raw)
        cdat.append(0)
        chdr.extend(struct.pack("<II", off, len(raw)))
    if len(cdat) % 4:
        cdat.extend(b"\x00" * (4 - (len(cdat) % 4)))
    return bytes(chdr), bytes(cdat)


def _make_synthetic_surfaces_v3() -> bytes:
    strs = [
        "",
        "Surface",
        "surfaceid",
        "type",
        "super",
        "description",
        "texture",
        "unlock_level",
        "unlock_event",
        "thumbnail_override",
        "model",
        "buy_price_simoleons",
        "buy_price_lsp",
        "abstract",
        "vertical_tiling",
        "top_floor",
        "width",
        "sort_key",
        "surfaces",
        "SurfaceType",
        "WallInterior",
        "Floor",
        "FLOOR_BASE",
        "floor_base",
    ]
    si = {s: i for i, s in enumerate(strs)}
    stru = struct.pack("<HHH", si["Surface"], 1, 16)
    flds = [
        (0, 0x000F, 0, 0),
        (si["surfaceid"], 0x0014, 0, 0),
        (si["type"], 0x0012, 4, 0),
        (si["super"], 0x0014, 8, 0),
        (si["description"], 0x0014, 10, 0),
        (si["texture"], 0x000D, 12, 0),
        (si["unlock_level"], 0x0001, 14, 0),
        (si["unlock_event"], 0x0014, 16, 0),
        (si["thumbnail_override"], 0x000D, 18, 0),
        (si["model"], 0x000D, 20, 0),
        (si["buy_price_simoleons"], 0x0003, 22, 0),
        (si["buy_price_lsp"], 0x0003, 24, 0),
        (si["abstract"], 0x0009, 26, 0),
        (si["vertical_tiling"], 0x0014, 28, 0),
        (si["top_floor"], 0x0009, 30, 0),
        (si["width"], 0x0005, 32, 0),
        (si["sort_key"], 0x0005, 36, 0),
    ]
    fiel = b"".join(struct.pack("<HHHH", *f) for f in flds)

    data = bytearray()
    ohdr: list[int] = []
    # obj 0: root table
    ohdr.append((0 << 3) | 1)
    data.extend(struct.pack("<HH HHHHI", 1, 16, si["surfaces"], 0x000F, 12, 0, 1))
    # obj 1: 1-row Surface array (stride 40)
    ohdr.append((len(data) << 3) | 2)
    row = bytearray(40)
    struct.pack_into("<H", row, 0, si["FLOOR_BASE"])
    struct.pack_into("<I", row, 4, 1)
    struct.pack_into("<H", row, 12, si["floor_base"])
    struct.pack_into("<H", row, 22, 100)
    data.extend(struct.pack("<II", 0x00000010, 1) + row)
    # obj 2: enum array SurfaceType
    ohdr.append((len(data) << 3) | 2)
    data.extend(struct.pack("<IIHH", 0x0000000D, 2, si["WallInterior"], si["Floor"]))
    enum = struct.pack("<II", si["SurfaceType"], 2)

    chdr, cdat = _encode_str_table(strs)
    return serialize_sbin(
        3,
        [
            (b"ENUM", enum),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", b"".join(struct.pack("<I", h) for h in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )


def _make_synthetic_objects_econ_v3() -> bytes:
    strs = ["", "ObjectEconomy", "objectid", "simoleons", "lp", "sp", "unlock_level", "quality", "objects_economy", "OBJ_OLD"]
    si = {s: i for i, s in enumerate(strs)}
    stru = struct.pack("<HHH", si["ObjectEconomy"], 1, 6)
    flds = [
        (0, 0x000F, 0, 0),
        (si["objectid"], 0x0014, 0, 0),
        (si["simoleons"], 0x0005, 4, 0),
        (si["lp"], 0x0005, 8, 0),
        (si["sp"], 0x0005, 12, 0),
        (si["unlock_level"], 0x0001, 16, 0),
        (si["quality"], 0x0001, 17, 0),
    ]
    fiel = b"".join(struct.pack("<HHHH", *f) for f in flds)
    row = bytearray(20)
    struct.pack_into("<HiiiBB", row, 0, si["OBJ_OLD"], 500, 0, 0, 1, 2)
    data = bytearray()
    data.extend(struct.pack("<HH HHHHI", 1, 16, si["objects_economy"], 0x000F, 12, 0, 1))
    arr_off = len(data)
    data.extend(struct.pack("<II", 0x00000010, 1) + row)
    ohdr = struct.pack("<II", (0 << 3) | 1, (arr_off << 3) | 2)
    chdr, cdat = _encode_str_table(strs)
    return serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", ohdr),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )


def _make_synthetic_objects_v3() -> bytes:
    obj_field_defs = [
        ("typeid", 0x0014, 0),
        ("supertype", 0x0014, 2),
        ("sort_key", 0x0005, 4),
        ("description", 0x0014, 8),
        ("description_long", 0x0014, 10),
        ("action_icon_path", 0x000D, 12),
        ("inventory_icon_path", 0x000D, 14),
        ("special_icon_path", 0x000D, 16),
        ("buy_category", 0x0013, 20),
        ("buy_category_ext", 0x0013, 24),
        ("sell_category", 0x0013, 28),
        ("sell_category_ext", 0x0013, 32),
        ("occupied_count", 0x0005, 36),
        ("footprint_width", 0x0001, 40),
        ("footprint_height", 0x0001, 41),
        ("footprint_flags", 0x0013, 44),
        ("mesh", 0x000D, 48),
        ("locator", 0x0014, 50),
        ("flags", 0x0013, 52),
        ("build_flags", 0x0013, 56),
        ("interest_points", 0x0011, 60),
        ("interest_point_groups", 0x0011, 64),
        ("actions", 0x0011, 68),
        ("abstract", 0x0009, 72),
        ("extra", 0x000F, 76),
        ("random_interest_points", 0x0009, 80),
        ("motive_adjust_modifier", 0x000A, 84),
        ("unlock_event", 0x0014, 88),
        ("cas_mesh_group", 0x000D, 90),
        ("components", 0x000F, 92),
        ("thumbnail", 0x000F, 96),
        ("interest_point_repositions", 0x0011, 100),
    ]
    thumb_field_defs = [
        ("yaw", 0x000A, 0),
        ("pitch", 0x000A, 4),
        ("fov", 0x000A, 8),
        ("anim", 0x0014, 12),
        ("root_node", 0x0014, 14),
        ("distance", 0x000A, 16),
    ]
    strs = [
        "",
        "ObjectType",
        "Thumbnail",
        "object_types",
        "OBJ_BASE",
        "base.m3g",
        "texture_overrides",
        "texture_override_id",
        "texture_name",
        *(fn for fn, _, _ in obj_field_defs),
        *(fn for fn, _, _ in thumb_field_defs),
    ]
    si = {s: i for i, s in enumerate(strs)}
    stru = struct.pack("<HHH HHH", si["ObjectType"], 1, len(obj_field_defs), si["Thumbnail"], 1 + len(obj_field_defs), len(thumb_field_defs))
    flds = [(0, 0x000F, 0, 0)]
    flds.extend((si[fn], ft, fo, 0) for fn, ft, fo in obj_field_defs)
    flds.extend((si[fn], ft, fo, 0) for fn, ft, fo in thumb_field_defs)
    fiel = b"".join(struct.pack("<HHHH", *f) for f in flds)

    data = bytearray()
    ohdr: list[int] = []
    # obj 0: root table
    ohdr.append((0 << 3) | 1)
    data.extend(struct.pack("<HH HHHHI", 1, 16, si["object_types"], 0x000F, 12, 0, 1))
    # obj 1: object_types array [2]
    ohdr.append((len(data) << 3) | 2)
    data.extend(struct.pack("<III", 0x0000000F, 1, 2))
    # obj 2: OBJ_BASE struct (pad to off%4==2)
    data.extend(b"\x00\x00")
    assert len(data) % 4 == 2
    ohdr.append((len(data) << 3) | 0)
    body = bytearray(104)
    struct.pack_into("<H", body, 0, si["OBJ_BASE"])
    struct.pack_into("<H", body, 48, si["base.m3g"])
    body[72] = 1
    for fo in (60, 64, 68, 76, 92, 96, 100):
        struct.pack_into("<I", body, fo, 0xFFFFFFFF)
    data.extend(struct.pack("<H", 0) + body)
    if len(data) % 4:
        data.extend(b"\x00" * (4 - len(data) % 4))
    chdr, cdat = _encode_str_table(strs)
    return serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", b"".join(struct.pack("<I", h) for h in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )


def _make_synthetic_strings_v3() -> bytes:
    strs = ["", "StringPair", "stringid", "string", "halversion", "StringTable", "name", "halsnapshot", "halcategorycode", "stringpairs", "stringdata", "ENG_US", "STR_OLD", "Old Text"]
    si = {s: i for i, s in enumerate(strs)}
    stru = struct.pack("<HHH HHH", si["StringPair"], 1, 3, si["StringTable"], 4, 4)
    flds = [
        (0, 0x000F, 0, 0),
        (si["stringid"], 0x000D, 0, 0),
        (si["string"], 0x000D, 2, 0),
        (si["halversion"], 0x0005, 4, 0),
        (si["name"], 0x000D, 0, 0),
        (si["halsnapshot"], 0x0009, 2, 0),
        (si["halcategorycode"], 0x0005, 4, 0),
        (si["stringpairs"], 0x0011, 8, 0),
    ]
    fiel = b"".join(struct.pack("<HHHH", *f) for f in flds)
    data = bytearray()
    ohdr: list[int] = []
    ohdr.append((0 << 3) | 1)
    data.extend(struct.pack("<HH HHHHI", 1, 16, si["stringdata"], 0x000F, 12, 0, 1))
    data.extend(b"\x00\x00")
    ohdr.append((len(data) << 3) | 0)
    tbl = bytearray(12)
    struct.pack_into("<H", tbl, 0, si["ENG_US"])
    struct.pack_into("<I", tbl, 8, 2)
    data.extend(struct.pack("<H", 1) + tbl)
    ohdr.append((len(data) << 3) | 2)
    data.extend(struct.pack("<II HHi", 0x00000010, 1, si["STR_OLD"], si["Old Text"], 0))
    chdr, cdat = _encode_str_table(strs)
    return serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", b"".join(struct.pack("<I", h) for h in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )


def test_merge_surfaces_and_objects_economy_preserve_integrity() -> None:
    s_raw = _make_synthetic_surfaces_v3()
    merged_s, cnt_s = merge_surfaces_v3(
        s_raw,
        [
            {
                "surfaceid": "WALL_NEW_01",
                "type": 0,
                "super": "",
                "description": "STR_WALL_01",
                "texture": "wall_new_01",
                "unlock_level": 2,
                "buy_price_simoleons": 350,
                "sort_key": 99,
            },
            # Duplicate should be ignored
            {"surfaceid": "FLOOR_BASE", "type": 1, "texture": "floor_base"},
        ],
    )
    assert cnt_s == 1
    validate_v3_sbin_integrity("surfaces.sb", merged_s)
    rows = SbinDoc(merged_s).read_inline_array("surfaces")
    assert [r["surfaceid"] for r in rows] == ["FLOOR_BASE", "WALL_NEW_01"]
    assert rows[1]["top_floor"] == 0
    assert rows[1]["buy_price_simoleons"] == 350

    e_raw = _make_synthetic_objects_econ_v3()
    merged_e, cnt_e = merge_objects_economy_v3(
        e_raw,
        [{"objectid": "OBJ_NEW", "simoleons": 1200, "lp": 0, "sp": 0, "unlock_level": 3, "quality": 2}],
    )
    assert cnt_e == 1
    validate_v3_sbin_integrity("objects_economy.sb", merged_e)
    erows = SbinDoc(merged_e).read_inline_array("objects_economy")
    assert [r["objectid"] for r in erows] == ["OBJ_OLD", "OBJ_NEW"]
    assert erows[1]["simoleons"] == 1200


def test_merge_objects_alignment_thumbnail_and_texture_overrides() -> None:
    o_raw = _make_synthetic_objects_v3()
    merged_o, cnt_o = merge_objects_v3(
        o_raw,
        [
            {
                "typeid": "OBJ_LAMP_V119",
                "supertype": "OBJ_BASE",
                "description": "STRING_OBJ_LAMP_V119",
                "buy_category": 1 << 4,
                "footprint_width": 1,
                "footprint_height": 1,
                "mesh": "indprop_lamp_v119.m3g",
                "motive_adjust_modifier": 1.0,
                "thumbnail": {"yaw": 20.0, "pitch": 15.0, "fov": 45.0, "anim": "", "root_node": "", "distance": 0.0},
                "texture_overrides": [("opaque_body", "texture_lamp_v119_blue.m3g")],
            }
        ],
    )
    assert cnt_o == 1
    metrics = validate_v3_sbin_integrity("objects.sb", merged_o)
    assert metrics["objects"] > 3

    doc = SbinDoc(merged_o)
    arr_oid, _ = doc.find_root_array_oid("object_types")
    oids = doc.read_obj_ref_array_oids(arr_oid)
    assert len(oids) == 2

    new_off, _ot, _nxt = doc.obj_bounds(oids[1])
    assert new_off % 4 == 2
    _sn, obj_rec = doc.read_struct_at(new_off)
    assert obj_rec["typeid"] == "OBJ_LAMP_V119"
    assert obj_rec["supertype"] == "OBJ_BASE"
    assert obj_rec["buy_category"] == 16
    assert obj_rec["thumbnail"] != 0xFFFFFFFF
    assert obj_rec["extra"] != 0xFFFFFFFF

    th_off, th_ot, _ = doc.obj_bounds(obj_rec["thumbnail"])
    assert th_ot == 0 and th_off % 4 == 2
    _tsn, th_rec = doc.read_struct_at(th_off)
    assert th_rec["fov"] == pytest.approx(45.0)

    ex_tbl = doc.read_ot1_table(obj_rec["extra"])
    assert ex_tbl[0][0] == "texture_overrides"
    sub_oids = doc.read_obj_ref_array_oids(int(ex_tbl[0][3]))
    assert len(sub_oids) == 1
    sub_tbl = {k: v for k, _ft, _fe, v in doc.read_ot1_table(sub_oids[0])}
    assert sub_tbl == {
        "texture_override_id": "opaque_body",
        "texture_name": "texture_lamp_v119_blue.m3g",
    }


def test_merge_strings_v3_and_u16_overflow_guard() -> None:
    raw = _make_synthetic_strings_v3()
    merged, added = merge_strings_v3(
        raw,
        [("STR_NEW_1", "Modern Sofa"), ("STR_OLD", "Ignored Duplicate")],
    )
    assert added == 1
    validate_v3_sbin_integrity("sims3_deluxe_ios.sb", merged)

    doc = SbinDoc(merged)
    pairs_oid = doc.read_struct_at(doc.obj_bounds(1)[0])[1]["stringpairs"]
    off, _, _ = doc.obj_bounds(pairs_oid)
    _et, cnt = struct.unpack_from("<II", doc.data, off)
    assert cnt == 2
    assert struct.unpack_from("<i", doc.data, off + 8 + 1 * 8 + 4)[0] == -1

    huge_pairs = [(f"K_{i}", f"V_{i}") for i in range(MAX_U16_STRINGS // 2 + 50)]
    with pytest.raises(ValueError, match="limit exceeded"):
        merge_strings_v3(raw, huge_pairs)


def test_convert_texturepack_v4_remap_and_extra_sprites() -> None:
    from PIL import Image

    # Build a minimal SBIN v4 TexturePack with one 4x4 PNG Box named "prof/test.png"
    import io
    img = Image.new("RGBA", (4, 4), (200, 10, 10, 255))
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()

    strs = [
        "",
        "ImageFormatType",
        "PNG",
        "TexturePack",
        "Version",
        "boxes",
        "Box",
        "name",
        "content_scale",
        "source_width",
        "source_height",
        "source_rect",
        "image",
        "dest_rect",
        "min_width",
        "min_height",
        "max_width",
        "max_height",
        "stream_texture",
        "patch_left",
        "patch_top",
        "patch_right",
        "patch_bottom",
        "mirror_x",
        "mirror_y",
        "repeat_texture",
        "Image",
        "format",
        "data",
        "width",
        "height",
        "Rectangle",
        "x",
        "y",
        "prof/test.png",
    ]
    chdr, cdat = _encode_str_table(strs)
    s = {name: i for i, name in enumerate(strs)}
    stru = struct.pack("<HHH HHH HHH HHH", s["TexturePack"], 1, 2, s["Box"], 3, 19, s["Image"], 22, 4, s["Rectangle"], 26, 4)
    fiel = b"".join(
        [
            struct.pack("<HHHH", 0, 0x000F, 0, 0),
            struct.pack("<HHHH", s["Version"], 0x0005, 0, 0),
            struct.pack("<HHHH", s["boxes"], 0x0011, 4, 0),
            struct.pack("<HHHH", s["name"], 0x000D, 0, 0),
            struct.pack("<HHHH", s["content_scale"], 0x0005, 4, 0),
            struct.pack("<HHHH", s["source_width"], 0x0005, 8, 0),
            struct.pack("<HHHH", s["source_height"], 0x0005, 12, 0),
            struct.pack("<HHHH", s["source_rect"], 0x000F, 16, 0),
            struct.pack("<HHHH", s["image"], 0x000F, 20, 0),
            struct.pack("<HHHH", s["dest_rect"], 0x000F, 24, 0),
            struct.pack("<HHHH", s["min_width"], 0x0005, 28, 0),
            struct.pack("<HHHH", s["min_height"], 0x0005, 32, 0),
            struct.pack("<HHHH", s["max_width"], 0x0005, 36, 0),
            struct.pack("<HHHH", s["max_height"], 0x0005, 40, 0),
            struct.pack("<HHHH", s["stream_texture"], 0x0009, 44, 0),
            struct.pack("<HHHH", s["patch_left"], 0x0005, 48, 0),
            struct.pack("<HHHH", s["patch_top"], 0x0005, 52, 0),
            struct.pack("<HHHH", s["patch_right"], 0x0005, 56, 0),
            struct.pack("<HHHH", s["patch_bottom"], 0x0005, 60, 0),
            struct.pack("<HHHH", s["mirror_x"], 0x0009, 64, 0),
            struct.pack("<HHHH", s["mirror_y"], 0x0009, 65, 0),
            struct.pack("<HHHH", s["repeat_texture"], 0x0009, 66, 0),
            struct.pack("<HHHH", s["format"], 0x0012, 0, 0),
            struct.pack("<HHHH", s["data"], 0x0016, 4, 0),
            struct.pack("<HHHH", s["width"], 0x0005, 8, 0),
            struct.pack("<HHHH", s["height"], 0x0005, 12, 0),
            struct.pack("<HHHH", s["x"], 0x0005, 0, 0),
            struct.pack("<HHHH", s["y"], 0x0005, 4, 0),
            struct.pack("<HHHH", s["width"], 0x0005, 8, 0),
            struct.pack("<HHHH", s["height"], 0x0005, 12, 0),
        ]
    )

    data = bytearray()
    ohdr: list[int] = []
    # obj 0: root ot=1
    ohdr.append((len(data) << 3) | 1)
    data.extend(b"\x00" * 16)
    # obj 1: TexturePack (ver=0, boxes=oid 2)
    ohdr.append((len(data) << 3) | 0)
    data.extend(struct.pack("<HII", 0, 0, 2))
    # obj 2: boxes array [oid 3]
    ohdr.append((len(data) << 3) | 2)
    data.extend(struct.pack("<III", 0x0000000F, 1, 3))
    # obj 3: Box struct (68B)
    ohdr.append((len(data) << 3) | 0)
    box = bytearray(70)
    struct.pack_into("<HIIIIIII", box, 0, 1, s["prof/test.png"], 1, 4, 4, 0xFFFFFFFF, 4, 0xFFFFFFFF)
    data.extend(box)
    # obj 4: Image struct (format=0=PNG, bidx=0, 4x4)
    ohdr.append((len(data) << 3) | 0)
    data.extend(struct.pack("<HIIII", 2, 0, 0, 4, 4))
    # obj 5: ImageFormatType enum array [PNG]
    ohdr.append((len(data) << 3) | 2)
    data.extend(struct.pack("<IIH", 0x0000000D, 1, s["PNG"]))

    enum = struct.pack("<II", s["ImageFormatType"], 5)
    v4_barg = SBIN_V4_UNCOMPRESSED_BARG_PREFIX + png_bytes
    v4_raw = serialize_sbin(
        4,
        [
            (b"ENUM", enum),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", b"".join(struct.pack("<I", v) for v in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
            (b"BULK", struct.pack("<II", 0, len(v4_barg))),
            (b"BARG", v4_barg),
        ],
    )

    extra_img = Image.new("RGBA", (8, 8), (10, 200, 10, 255))
    v3_out = convert_texturepack_v4_to_v3(
        v4_raw,
        allowed_names={"prof/test.png"},
        name_remap={"prof/test.png": "prof/test.tif"},
        extra_sprites=[("hud_icons/added.tif", extra_img)],
    )
    doc = SbinDoc(v3_out)
    assert "prof/test.tif" in doc.str_to_idx
    assert "hud_icons/added.tif" in doc.str_to_idx
    decoded = extract_v3_texturepack_sprite(v3_out, "hud_icons/added.tif")
    assert decoded is not None and decoded.size == (8, 8)
    assert decoded.getpixel((4, 4)) == (10, 200, 10, 255)


def test_patch_sbin_community_event_buildables_clears_date_locks() -> None:
    strs = ["", "hide_while_date_locked", "lock_until_date_event", "EVENT_HEALTHY_LIVING_QUEST_AVAILABLE"]
    chdr, cdat = _encode_str_table(strs)
    d = bytearray(struct.pack("<HH", 2, 24))
    d.extend(struct.pack("<HHHHBB", 1, 0x09, 12, 0, 1, 0))
    d.extend(struct.pack("<HHHHH", 2, 0x0D, 22, 0, 3))
    d.extend(b"\x00\x00")
    raw = serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", b""),
            (b"FIEL", b""),
            (b"OHDR", struct.pack("<I", (0 << 3) | 1)),
            (b"DATA", bytes(d)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )
    patched, count = patch_sbin_community_event_buildables(raw)
    assert count == 2
    tbl = {k: v for k, _ft, _fe, v in SbinDoc(patched).read_ot1_table(0)}
    assert tbl["hide_while_date_locked"] == 0
    assert tbl["lock_until_date_event"] == ""


def test_read_v119_texture_overrides_allows_safe_metadata_and_rejects_unsafe() -> None:
    strs = [
        "",
        "height",
        "ignore_overriding_appearances",
        "texture_overrides",
        "texture_override_id",
        "texture_name",
        "surface",
        "tex_a.m3g",
        "construction_layout",
        "_hud_construct",
    ]
    chdr, cdat = _encode_str_table(strs)
    s = {name: i for i, name in enumerate(strs)}

    # obj 0: safe metadata + texture_overrides -> arr obj 1 -> subtable obj 2
    d0 = bytearray(struct.pack("<HH", 3, 38))
    d0.extend(struct.pack("<HHHHi", s["height"], 0x05, 12, 0, 2))
    d0.extend(struct.pack("<HHHHBB", s["ignore_overriding_appearances"], 0x09, 24, 0, 1, 0))
    d0.extend(struct.pack("<HHHHI", s["texture_overrides"], 0x0F, 34, 0, 1))
    d1 = struct.pack("<III", 0x0000000F, 1, 2)
    d2 = bytearray(struct.pack("<HH", 2, 24))
    d2.extend(struct.pack("<HHHHH", s["texture_override_id"], 0x0D, 12, 0, s["surface"]))
    d2.extend(struct.pack("<HHHHH", s["texture_name"], 0x0D, 22, 0, s["tex_a.m3g"]))
    d2.extend(b"\x00\x00")

    # obj 3: unsafe key `construction_layout`
    d3 = bytearray(struct.pack("<HH", 1, 14))
    d3.extend(struct.pack("<HHHHH", s["construction_layout"], 0x0D, 12, 0, s["_hud_construct"]))
    d3.extend(b"\x00\x00")

    data = bytearray()
    ohdr: list[int] = []
    for ot, chunk in ((1, d0), (2, d1), (1, d2), (1, d3)):
        ohdr.append((len(data) << 3) | ot)
        data.extend(chunk)

    raw = serialize_sbin(
        4,
        [
            (b"ENUM", b""),
            (b"STRU", b""),
            (b"FIEL", b""),
            (b"OHDR", b"".join(struct.pack("<I", v) for v in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", chdr),
            (b"CDAT", cdat),
        ],
    )
    doc = SbinDoc(raw)
    assert _read_v119_texture_overrides(doc, 0) == [("surface", "tex_a.m3g")]
    assert _read_v119_texture_overrides(doc, 3) is None


def test_pick_with_pins_preserves_pinned_items_first() -> None:
    buckets = {
        "Living": ["L1", "L2", "L3"],
        "Bedroom": ["B1", "B2"],
        "Kitchen": ["K1", "K2"],
    }
    picked = _pick_with_pins(
        buckets,
        ("Living", "Bedroom", "Kitchen"),
        4,
        {"K2", "L3"},
        lambda x: x,
    )
    assert set(picked) >= {"K2", "L3"}
    assert len(picked) == 4
    assert picked[:2] == ["L3", "K2"]


def test_remap_enum_bitmask_and_m3g_refs() -> None:
    v4_names = ["Zero", "Kitchen", "BestSellers", "GarageDoors", "Lighting"]
    v3_map = {"Zero": 0, "Kitchen": 1, "Social": 2, "Lighting": 7}
    # Bits 1 (Kitchen) + 3 (GarageDoors, absent in v3) + 4 (Lighting) -> bits 1 and 7 in v3
    remapped = remap_enum_bitmask((1 << 1) | (1 << 3) | (1 << 4), v4_names, v3_map)
    assert remapped == ((1 << 1) | (1 << 7))

    inner = b"\x01" + struct.pack("<I", 32) + b"../textures/texture_lamp_a.m3g\x00\x00"
    z = zlib.compress(inner)
    sec_hdr = struct.pack("<BII", 1, 9 + len(z) + 4, len(inner))
    fake_m3g = b"\xabIM4M3G\xbb\r\n\x1a\n" + sec_hdr + z + b"\x00\x00\x00\x00"
    assert extract_m3g_texture_refs(fake_m3g) == ["texture_lamp_a.m3g"]
