"""Clean-room unit tests for SBIN v4->v3 conversion, IM3M3G textures, ARC0 .bar, FMASZ3, and manifest_400."""

from __future__ import annotations

import hashlib
import io
import struct
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from sfp_server.app import create_app
from sfp_server.cdn.converter import (
    IM3M3G_MAGIC,
    IM4M3G_MAGIC,
    M3G_FMT_PVRTC_RGB4,
    M3G_FMT_PVRTC_RGBA4,
    M3G_FMT_RGB888,
    M3G_FMT_RGBA8888,
    build_arc0_bar,
    build_empty_im4m3g,
    build_silent_mp3,
    convert_texturepack_v4_to_v3,
    encode_im3m3g_texture,
    extract_v3_texturepack_sprite,
    lz4_decompress_block,
    parse_arc0_bar,
)
from sfp_server.cdn.pack import (
    FMASZ3_MAGIC,
    build_datapush_pack,
    compress_fmasz3,
    decompress_fmasz3,
    parse_asset_list_bytes,
    verify_pack_file,
)
from sfp_server.cdn.sbin import (
    SBIN_V4_UNCOMPRESSED_BARG_PREFIX,
    build_datapush_manifest_sb,
    clear_sbin_unlock_symbols,
    disable_sbin_killswitches,
    downgrade_sbin_v4_to_v3,
    fnv1_32,
    parse_sbin_chunks,
    serialize_sbin,
    shift_sbin_event_dates,
)
from sfp_server.config import ServerSettings


def test_sbin_v4_to_v3_downgrade_strips_prefix_and_validates_crcs():
    blob0 = b"\x11\x22\x33\x44" * 7  # 28 bytes (non-16-aligned to test 16B repacking)
    blob1 = b"\xaa\xbb\xcc\xdd" * 4  # 16 bytes

    v4_barg = SBIN_V4_UNCOMPRESSED_BARG_PREFIX + blob0
    # Pad to 16 bytes before second entry
    v4_barg += b"\x00" * ((16 - (len(v4_barg) % 16)) % 16)
    off1 = len(v4_barg)
    v4_barg += SBIN_V4_UNCOMPRESSED_BARG_PREFIX + blob1

    v4_bulk = struct.pack("<IIII", 0, 16 + len(blob0), off1, 16 + len(blob1))
    v4_bytes = serialize_sbin(
        4,
        [
            (b"ENUM", b""),
            (b"STRU", b""),
            (b"FIEL", b""),
            (b"OHDR", struct.pack("<I", 1)),
            (b"DATA", b"\x00\x00\x04\x00"),
            (b"CHDR", struct.pack("<II", 0, 0)),
            (b"CDAT", b"\x00\x00\x00\x00"),
            (b"BULK", v4_bulk),
            (b"ALGN", b""),
            (b"BARG", v4_barg),
        ],
    )

    v3_bytes = downgrade_sbin_v4_to_v3(v4_bytes)
    ver, chunks = parse_sbin_chunks(v3_bytes)
    assert ver == 3

    # Verify every single chunk CRC matches FNV-1
    for c in chunks:
        assert c.crc == fnv1_32(c.payload), f"Bad FNV-1 CRC on {c.tag!r}"

    ch_map = {c.tag: c.payload for c in chunks}
    o0, s0, o1, s1 = struct.unpack("<IIII", ch_map[b"BULK"])
    assert o0 == 0 and s0 == len(blob0)
    assert o1 % 16 == 0 and s1 == len(blob1)
    assert ch_map[b"BARG"][o0 : o0 + s0] == blob0
    assert ch_map[b"BARG"][o1 : o1 + s1] == blob1

    # Verify BARG payload starts on an exact 16-byte file boundary
    barg_header_pos = v3_bytes.index(b"BARG")
    assert (barg_header_pos + 12) % 16 == 0

    # Idempotent on already-v3 input
    assert downgrade_sbin_v4_to_v3(v3_bytes) == v3_bytes


def test_im3m3g_texture_formats_and_mipmap_chain():
    import texture2ddecoder

    # 1. Opaque square PoT 64x64 -> native PVRTC 4bpp RGB (0x7c), exact IPA mip-chain byte count (2816)
    opaque = Image.new("RGBA", (64, 64), (200, 100, 50, 255))
    m3g_pvr = encode_im3m3g_texture(opaque, mode="pvrtc4", max_dim=256)
    assert m3g_pvr.startswith(IM3M3G_MAGIC)
    assert m3g_pvr[-4:] == b"\x00\x00\x00\x00"
    sec_tot, sec_unc = struct.unpack_from("<II", m3g_pvr, 13)
    assert sec_tot == sec_unc == len(m3g_pvr) - 12
    # Obj 1 starts at 12 + 9 + 17 = 38; Image2D header starts at 38 + 5 = 43
    fmt = m3g_pvr[43 + 12]
    w, h, zero, pix_len = struct.unpack_from("<IIII", m3g_pvr, 43 + 14)
    # 64x64 PVRTC 4bpp: 2048 + 512 + 128 + 32*4 = 2816 bytes (matches native IPA texture_smoke_puff.m3g)
    assert fmt == M3G_FMT_PVRTC_RGB4
    assert (w, h, zero, pix_len) == (64, 64, 0, 2816)

    # Round-trip decode level 0 via texture2ddecoder and verify color fidelity
    mip0 = m3g_pvr[43 + 30 : 43 + 30 + 2048]
    dec_bgra = texture2ddecoder.decode_pvrtc(mip0, 64, 64, False)
    b, g, r, a = dec_bgra[0], dec_bgra[1], dec_bgra[2], dec_bgra[3]
    assert abs(r - 200) <= 12 and abs(g - 100) <= 12 and abs(b - 50) <= 12 and a == 255

    # Explicit rgb24_rgba32 mode -> RGB888 (0x63)
    opaque16 = Image.new("RGBA", (16, 16), (200, 100, 50, 255))
    m3g_888 = encode_im3m3g_texture(opaque16, mode="rgb24_rgba32", max_dim=256)
    assert m3g_888[43 + 12] == M3G_FMT_RGB888
    assert struct.unpack_from("<I", m3g_888, 43 + 26)[0] == 341 * 3

    # 2. Alpha square PoT 16x16 -> native PVRTC 4bpp RGBA (0x7d), 128 + 32*4 = 256 bytes
    smooth = Image.new("RGBA", (16, 16), (120, 180, 240, 128))
    m3g_pvra = encode_im3m3g_texture(smooth, mode="pvrtc4", max_dim=256)
    assert m3g_pvra[43 + 12] == M3G_FMT_PVRTC_RGBA4
    assert struct.unpack_from("<I", m3g_pvra, 43 + 26)[0] == 128 + 32 * 4
    m3g_8888 = encode_im3m3g_texture(smooth, mode="rgb24_rgba32", max_dim=256)
    assert m3g_8888[43 + 12] == M3G_FMT_RGBA8888

    # 3. Non-square textures automatically fall back to RGB888/RGBA8888 (PowerVR SGX requires square PVRTC)
    big = Image.new("RGBA", (512, 256), (10, 20, 30, 255))
    m3g_capped = encode_im3m3g_texture(big, mode="pvrtc4", max_dim=128)
    assert m3g_capped[43 + 12] == M3G_FMT_RGB888
    cw, ch = struct.unpack_from("<II", m3g_capped, 43 + 14)
    assert (cw, ch) == (128, 64)


def test_arc0_bar_roundtrip():
    entries = [
        ("alpha_hair_a.m3g", b"\xabIM3M3G\xbb" + b"\x01" * 101),
        ("paintover_shirt_b.m3g", b"\xabIM3M3G\xbb" + b"\x02" * 203),
    ]
    bar_bytes = build_arc0_bar(entries, preset=1)
    assert bar_bytes[:4] == b"ARC0"
    unpacked = parse_arc0_bar(bar_bytes)
    assert unpacked == entries


def test_fmasz3_datapush_pack_manifest_400_and_cdn_range(tmp_path: Path):
    raw_model = IM3M3G_MAGIC + b"\x42" * 4096
    raw_bar = build_arc0_bar([("shirt.m3g", b"\xabIM3M3G\xbb" + b"\x05" * 128)], preset=1)

    z = compress_fmasz3(raw_model)
    assert z.startswith(FMASZ3_MAGIC)
    assert len(z) < len(raw_model)
    assert decompress_fmasz3(z) == raw_model

    al_models, list_txt, pack_bin = build_datapush_pack(
        "datapush_dlc_models.txt",
        [("/published/models/test_chair.m3g", raw_model)],
        compress=True,
    )
    al_tex, tex_txt, tex_bin = build_datapush_pack(
        "datapush_dlc_sku_texture_pvrtc.txt",
        [("/published.texture_pvrtc/textures_cas/test_shirt.bar", raw_bar)],
        compress=True,
    )

    # .bar should stay uncompressed; .m3g should be FMASZ3-compressed
    assert al_models.assets[0].compressed_size < al_models.assets[0].uncompressed_size
    assert al_models.assets[0].uncompressed_md5 == hashlib.md5(raw_model).digest()
    assert al_tex.assets[0].compressed_size == al_tex.assets[0].uncompressed_size

    # Build SBIN v3 manifest_400
    manifest_bytes = build_datapush_manifest_sb([al_models, al_tex], data_push_id=7)
    ver, chunks = parse_sbin_chunks(manifest_bytes)
    assert ver == 3
    for c in chunks:
        assert c.crc == fnv1_32(c.payload)
    barg_pos = manifest_bytes.index(b"BARG")
    assert (barg_pos + 12) % 16 == 0

    # Write into a temporary CDN folder and verify pack integrity + HTTP Range serving
    fm_dir = tmp_path / "assets" / "fm-0036"
    fm_dir.mkdir(parents=True)
    (fm_dir / "manifest_400").write_bytes(manifest_bytes)
    models_pack_path = fm_dir / f"{al_models.md5.hex()}.bin"
    tex_pack_path = fm_dir / f"{al_tex.md5.hex()}.bin"
    models_pack_path.write_bytes(pack_bin)
    tex_pack_path.write_bytes(tex_bin)

    assert verify_pack_file(parse_asset_list_bytes(list_txt), models_pack_path) == []
    assert verify_pack_file(parse_asset_list_bytes(tex_txt), tex_pack_path) == []

    settings = ServerSettings(
        db_path=tmp_path / "sfp.sqlite3",
        data_dir=tmp_path / "data",
        assets_dir=tmp_path / "assets",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        r_man = client.get("/fm-0036/manifest_400")
        assert r_man.status_code == 200
        assert r_man.content == manifest_bytes

        r_range = client.get(
            f"/fm-0036/{al_models.md5.hex()}.bin",
            headers={"Range": "bytes=0-15"},
        )
        assert r_range.status_code == 206
        assert r_range.content == pack_bin[:16]
        assert r_range.headers["content-range"] == f"bytes 0-15/{len(pack_bin)}"


def test_lz4_block_silent_mp3_and_empty_im4m3g():
    # Simple literal + back-reference LZ4 block: 4 literals "ABCD" + match(off=4, len=4) -> "ABCDABCD"
    lz4_sample = bytes([0x40]) + b"ABCD" + struct.pack("<H", 4)
    assert lz4_decompress_block(lz4_sample) == b"ABCDABCD"

    mp3 = build_silent_mp3(frames=20)
    assert len(mp3) == 20 * 192
    assert mp3[:4] == b"\xff\xf3\x84\x64"
    assert mp3[21:25] == b"Info"
    assert struct.unpack_from(">II", mp3, 29) == (20, 20 * 192)

    m3g = build_empty_im4m3g("test_node")
    assert m3g.startswith(IM4M3G_MAGIC)
    assert m3g[-4:] == b"\x00\x00\x00\x00"
    tot, unc = struct.unpack_from("<II", m3g, 13)
    assert tot == unc == len(m3g) - 12


def test_shift_sbin_event_dates_and_clear_unlock_symbols():
    # Build minimal synthetic SBIN v3 with Date struct (STRU[0]) and House struct (STRU[1])
    strs = ["", "Date", "year", "month", "day", "hour", "utc", "House", "unlock_event", "UNLOCK_COM_EVENT_DAY_SPA_PRIZE_12"]
    cdat = bytearray()
    chdr = bytearray()
    for s in strs:
        off = len(cdat)
        raw_s = s.encode("utf-8")
        cdat.extend(raw_s + b"\x00")
        chdr.extend(struct.pack("<II", off, len(raw_s)))
    while len(cdat) % 4:
        cdat.append(0)

    stru = struct.pack("<HHH HHH", 1, 1, 5, 7, 6, 1)
    fiel = b"".join(
        [
            struct.pack("<HHHH", 0, 0x000F, 0, 0),
            # Date: year(0), month(4), day(8), hour(12), utc(16)
            struct.pack("<HHHH", 2, 0x0005, 0, 0),
            struct.pack("<HHHH", 3, 0x0005, 4, 0),
            struct.pack("<HHHH", 4, 0x0005, 8, 0),
            struct.pack("<HHHH", 5, 0x0005, 12, 0),
            struct.pack("<HHHH", 6, 0x0009, 16, 0),
            # House: unlock_event(0) type 0x14
            struct.pack("<HHHH", 8, 0x0014, 0, 0),
        ]
    )
    # obj[0]: standalone Date (2016-11-29 07:00 utc=1) -> 2 + 20 = 22 -> pad to 24B
    obj0 = struct.pack("<HIIIIBBBB", 0, 2016, 11, 29, 7, 1, 0, 0, 0)
    # obj[1]: typed array of 1 House struct with unlock_event = idx 9
    obj1 = struct.pack("<IIHH", (1 << 16) | 0x0010, 1, 9, 0)
    data = obj0 + obj1
    ohdr = struct.pack("<II", (0 << 3) | 0, (len(obj0) << 3) | 2)

    sb = serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", ohdr),
            (b"DATA", data),
            (b"CHDR", bytes(chdr)),
            (b"CDAT", bytes(cdat)),
        ],
    )

    shifted_sb, n_dates = shift_sbin_event_dates(sb, year_delta=10)
    assert n_dates == 1
    unlocked_sb, n_cleared = clear_sbin_unlock_symbols(shifted_sb)
    assert n_cleared == 1

    ver, chunks = parse_sbin_chunks(unlocked_sb)
    assert ver == 3
    for c in chunks:
        assert c.crc == fnv1_32(c.payload)
    new_data = dict((c.tag, c.payload) for c in chunks)[b"DATA"]
    # Date shifted 2016 -> 2026
    assert struct.unpack_from("<III", new_data, 2) == (2026, 11, 29)
    # House unlock_event cleared to 0 ("")
    assert struct.unpack_from("<H", new_data, len(obj0) + 8)[0] == 0


def test_disable_sbin_killswitches():
    # Minimal SBIN v3 with Feature(featureid, enabled) struct
    strs = ["", "Feature", "featureid", "enabled", "FEATURE_ENABLE_DRAPER", "FEATURE_ADOPTION"]
    cdat = bytearray()
    chdr = bytearray()
    for s in strs:
        off = len(cdat)
        raw_s = s.encode("utf-8")
        cdat.extend(raw_s + b"\x00")
        chdr.extend(struct.pack("<II", off, len(raw_s)))
    while len(cdat) % 4:
        cdat.append(0)

    stru = struct.pack("<HHH", 1, 1, 2)
    fiel = b"".join(
        [
            struct.pack("<HHHH", 0, 0x000F, 0, 0),
            struct.pack("<HHHH", 2, 0x000D, 0, 0),
            struct.pack("<HHHH", 3, 0x0009, 2, 0),
        ]
    )
    # obj[0]: FEATURE_ENABLE_DRAPER = 1 (padded to 8B); obj[1]: FEATURE_ADOPTION = 1
    obj0 = struct.pack("<HHBBBB", 0, 4, 1, 0, 0, 0)
    obj1 = struct.pack("<HHBBBB", 0, 5, 1, 0, 0, 0)
    data = obj0 + obj1
    ohdr = struct.pack("<II", (0 << 3) | 0, (len(obj0) << 3) | 0)

    sb = serialize_sbin(
        3,
        [
            (b"ENUM", b""),
            (b"STRU", stru),
            (b"FIEL", fiel),
            (b"OHDR", ohdr),
            (b"DATA", data),
            (b"CHDR", bytes(chdr)),
            (b"CDAT", bytes(cdat)),
        ],
    )

    patched, n_dis = disable_sbin_killswitches(sb)
    assert n_dis == 1
    _ver, chunks = parse_sbin_chunks(patched)
    for c in chunks:
        assert c.crc == fnv1_32(c.payload)
    new_data = dict((c.tag, c.payload) for c in chunks)[b"DATA"]
    # FEATURE_ENABLE_DRAPER -> 0, FEATURE_ADOPTION stays 1
    assert new_data[4] == 0
    assert new_data[len(obj0) + 4] == 1


def _build_synthetic_v4_texturepack() -> bytes:
    """Build a minimal SBIN v4 TexturePack with full PNG, full JPEG, and cropped atlas PNG sprites."""
    strs = [
        "",
        "ImageFormatType",
        "PNG",
        "JPEG",
        "TexturePack",
        "Box",
        "Image",
        "Rectangle",
        "ui/full_straight.tif",
        "ui/full_photo.tif",
        "ui/atlas_crop.tif",
    ]
    cdat = bytearray()
    chdr = bytearray()
    for s in strs:
        off = len(cdat)
        raw_s = s.encode("utf-8")
        cdat.extend(raw_s + b"\x00")
        chdr.extend(struct.pack("<II", off, len(raw_s)))
    while len(cdat) % 4:
        cdat.append(0)

    png_buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (200, 100, 50, 128)).save(png_buf, format="PNG")
    png_blob = png_buf.getvalue()

    jpg_buf = io.BytesIO()
    Image.new("RGB", (4, 4), (10, 20, 30)).save(jpg_buf, format="JPEG")
    jpg_blob = jpg_buf.getvalue()

    atlas_buf = io.BytesIO()
    Image.new("RGBA", (8, 8), (200, 100, 50, 128)).save(atlas_buf, format="PNG")
    atlas_blob = atlas_buf.getvalue()

    barg = bytearray()
    bulk_rows: list[tuple[int, int]] = []
    for raw in (png_blob, jpg_blob, atlas_blob):
        while len(barg) % 16:
            barg.append(0)
        off = len(barg)
        payload = SBIN_V4_UNCOMPRESSED_BARG_PREFIX + raw
        barg.extend(payload)
        bulk_rows.append((off, len(payload)))
    while len(barg) % 16:
        barg.append(0)

    # STRU: 0=TexturePack(s4), 1=Box(s5), 2=Image(s6), 3=Rectangle(s7)
    stru = struct.pack("<HHH HHH HHH HHH", 4, 0, 0, 5, 0, 0, 6, 0, 0, 7, 0, 0)
    data = bytearray()
    ohdr: list[int] = []

    def add_obj(ot: int, body: bytes) -> int:
        while len(data) % 4 != (2 if ot == 0 else 0):
            data.append(0)
        oid = len(ohdr)
        ohdr.append((len(data) << 3) | ot)
        data.extend(body)
        return oid

    # oid 0 unused placeholder table, oid 1 TexturePack -> boxes array oid 2
    add_obj(1, struct.pack("<HH", 0, 4))
    tp_oid = add_obj(0, struct.pack("<HII", 0, 1, 2))
    assert tp_oid == 1
    boxes_arr_oid = len(ohdr)
    ohdr.append(0)  # placeholder filled below

    rect_full = add_obj(0, struct.pack("<HIIII", 3, 0, 0, 4, 4))
    rect_crop = add_obj(0, struct.pack("<HIIII", 3, 2, 2, 4, 4))
    img_png = add_obj(0, struct.pack("<HIIII", 2, 0, 0, 4, 4))
    img_jpg = add_obj(0, struct.pack("<HIIII", 2, 1, 1, 4, 4))
    img_atlas = add_obj(0, struct.pack("<HIIII", 2, 0, 2, 8, 8))

    def make_box(name_i: int, sw: int, sh: int, img_oid: int, drect_oid: int) -> int:
        body = bytearray(2 + 68)
        struct.pack_into("<HIIIIIII", body, 0, 1, name_i, 1, sw, sh, 0xFFFFFFFF, img_oid, drect_oid)
        return add_obj(0, bytes(body))

    b0 = make_box(8, 4, 4, img_png, rect_full)
    b1 = make_box(9, 4, 4, img_jpg, rect_full)
    b2 = make_box(10, 4, 4, img_atlas, rect_crop)

    while len(data) % 4:
        data.append(0)
    ohdr[boxes_arr_oid] = (len(data) << 3) | 2
    data.extend(struct.pack("<IIIII", 0x0000000F, 3, b0, b1, b2))

    enum_oid = add_obj(2, struct.pack("<IIHH", 0x0000000D, 2, 2, 3))
    enum_bytes = struct.pack("<II", 1, enum_oid)

    return serialize_sbin(
        4,
        [
            (b"ENUM", enum_bytes),
            (b"STRU", stru),
            (b"FIEL", b""),
            (b"OHDR", b"".join(struct.pack("<I", v) for v in ohdr)),
            (b"DATA", bytes(data)),
            (b"CHDR", bytes(chdr)),
            (b"CDAT", bytes(cdat)),
            (b"BULK", b"".join(struct.pack("<II", o, s) for o, s in bulk_rows)),
            (b"ALGN", b""),
            (b"BARG", bytes(barg)),
        ],
    )


def _all_v3_texturepack_images_premultiplied(tp_v3_bytes: bytes) -> bool:
    """Return True iff every `Image` entry in an SBIN v3 TexturePack sets `is_alpha_premultiplied == 1`."""
    from sfp_server.cdn.backport import SbinDoc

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


def test_convert_texturepack_v4_to_v3_always_sets_premul_and_normalizes_pixels():
    v4_bytes = _build_synthetic_v4_texturepack()
    straight_extra = Image.new("RGBA", (6, 6), (200, 100, 50, 128))
    already_premul_extra = Image.new("RGBA", (6, 6), (50, 25, 10, 128))

    v3_bytes = convert_texturepack_v4_to_v3(
        v4_bytes,
        extra_sprites=[
            ("extra/straight.tif", straight_extra),
            ("extra/already_premul.tif", already_premul_extra),
        ],
    )

    assert _all_v3_texturepack_images_premultiplied(v3_bytes) is True

    # Straight-alpha PNG sprites are premultiplied once (200*128/255 ~= 100, etc.)
    for sp_name in ("ui/full_straight.tif", "ui/atlas_crop.tif", "extra/straight.tif"):
        decoded = extract_v3_texturepack_sprite(v3_bytes, sp_name)
        assert decoded is not None
        r, g, b, a = decoded.getpixel((1, 1))
        assert a == 128
        assert abs(r - 100) <= 1 and abs(g - 50) <= 1 and abs(b - 25) <= 1

    # Already-premultiplied sprite must not be darkened a second time
    decoded_premul = extract_v3_texturepack_sprite(v3_bytes, "extra/already_premul.tif")
    assert decoded_premul is not None
    assert decoded_premul.getpixel((1, 1)) == (50, 25, 10, 128)

    # Full JPEG preserves its payload with premul=1
    decoded_jpg = extract_v3_texturepack_sprite(v3_bytes, "ui/full_photo.tif")
    assert decoded_jpg is not None and decoded_jpg.size == (4, 4)
