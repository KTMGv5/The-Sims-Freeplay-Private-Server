"""Unit tests for Cloudcell CC_BinaryBlob checksum, boxing, and BinaryReader/Writer."""

from __future__ import annotations

import pytest

from sfp_server.cloudcell.blob import (
    BOX_RAW,
    BOX_XOR,
    BOX_ZLIB,
    BinaryBlobError,
    BinaryReader,
    BinaryWriter,
    box_data,
    cc_checksum,
    double_box,
    double_unbox,
    unbox_data,
)


def test_cc_checksum_edge_cases() -> None:
    assert cc_checksum(b"") == 0
    assert cc_checksum(b"\x05") == 5
    # Signed int8 lane: 0xFE == -2 -> unsigned 32-bit 0xFFFFFFFE
    assert cc_checksum(b"\xfe") == 0xFFFFFFFE
    # 2-byte chunk: 3 * (-4) = -12
    assert cc_checksum(b"\x03\xfc") == (-12) & 0xFFFFFFFF
    # 3-byte chunk: 2 * 3 * (-5) = -30
    assert cc_checksum(b"\x02\x03\xfb") == (-30) & 0xFFFFFFFF
    # 4-byte chunk: trunc-toward-zero division: (-7) / 2 == -3 (NOT Python floor -4)
    assert cc_checksum(bytes([7, 1, 255, 2])) == (-3) & 0xFFFFFFFF
    # 4-byte chunk with positive / negative divisor: 7 / (-2) == -3
    assert cc_checksum(bytes([7, 1, 1, 254])) == (-3) & 0xFFFFFFFF
    # 4-byte chunk with b[3] == 0 skips division: 5 * 6 * 7 = 210
    assert cc_checksum(bytes([5, 6, 7, 0])) == 210
    # Multi-chunk accumulation wraps mod 2^32
    assert cc_checksum(bytes([7, 1, 255, 2, 5, 6, 7, 0])) == (210 - 3) & 0xFFFFFFFF


@pytest.mark.parametrize("box_type", [BOX_RAW, BOX_ZLIB, BOX_XOR])
@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"A",
        b"hello world" * 50,
        bytes(range(256)),
    ],
)
def test_box_unbox_all_types(box_type: int, payload: bytes) -> None:
    boxed = box_data(payload, box_type, xor_seed=0x5A if box_type == BOX_XOR else None)
    unboxed, got_type = unbox_data(boxed)
    assert got_type == box_type
    assert unboxed == payload


def test_double_box_roundtrip() -> None:
    payload = b"The Sims FreePlay v5.26.1 Cloudcell payload" * 10
    wire = double_box(payload, xor_seed=0xAB)

    inner, outer_type = unbox_data(wire)
    assert outer_type == BOX_XOR
    plain, inner_type = unbox_data(inner)
    assert inner_type == BOX_ZLIB
    assert plain == payload
    assert double_unbox(wire) == payload


def test_unbox_detects_corruption_and_errors() -> None:
    boxed = bytearray(box_data(b"integrity check payload", BOX_ZLIB))
    boxed[-1] ^= 0x01
    with pytest.raises(BinaryBlobError, match="Checksum mismatch"):
        unbox_data(bytes(boxed))

    with pytest.raises(BinaryBlobError, match="too short"):
        unbox_data(b"\x00\x01\x02")

    with pytest.raises(BinaryBlobError, match="Unsupported"):
        box_data(b"abc", 99)


def test_binary_reader_writer_roundtrip() -> None:
    w = BinaryWriter()
    w.write_u32(0xDEADBEEF)
    w.write_i32(-123456)
    w.write_u64(0x0123456789ABCDEF)
    w.write_f64(1700000123.5)
    w.write_bool(True)
    w.write_bool(False)
    w.write_string("")
    w.write_string("iPad4,1 • 5.26.1")
    w.write_sub_blob(b"\x00\x01\x02\x03")

    r = BinaryReader(w.to_bytes())
    assert r.read_u32() == 0xDEADBEEF
    assert r.read_i32() == -123456
    assert r.read_u64() == 0x0123456789ABCDEF
    assert r.read_f64() == pytest.approx(1700000123.5)
    assert r.read_bool() is True
    assert r.read_bool() is False
    assert r.read_string() == ""
    assert r.read_string() == "iPad4,1 • 5.26.1"
    assert r.read_sub_blob() == b"\x00\x01\x02\x03"
    assert r.eof()

    with pytest.raises(BinaryBlobError, match="out of bounds"):
        r.read_u32()

    bad_bool = BinaryWriter()
    bad_bool.write_u32(2)
    with pytest.raises(BinaryBlobError, match="Invalid Cloudcell bool"):
        BinaryReader(bad_bool.to_bytes()).read_bool()
