"""Byte-accurate Cloudcell CC_BinaryBlob codec.

Reverse-engineered from The Sims FreePlay v5.26.1 iOS binary (`SIMS3_UNIVERSAL`):
- Checksum:   0x00c42abc
- BoxData:    0x00c1f886
- UnboxData:  0x00c1f9e0
- PackString: 0x00c23e24
- UnpackBool: 0x00c23cc0
"""

from __future__ import annotations

import secrets
import struct
import zlib

BOX_RAW = 0
BOX_ZLIB = 1
BOX_XOR = 2


class BinaryBlobError(ValueError):
    """Raised when a Cloudcell BinaryBlob is malformed or fails verification."""


def cc_checksum(buf: bytes | bytearray | memoryview) -> int:
    """Compute the exact Cloudcell 32-bit checksum (sub_c42abc) over `buf`.

    Processes 4-byte chunks with signed 8-bit lanes:
        acc = int8(b[0])
        if len > 1: acc = int32(acc * int8(b[1]))
        if len > 2: acc = int32(acc * int8(b[2]))
        if len > 3 and int8(b[3]) != 0: acc = int32(trunc_div(acc, int8(b[3])))
        total = (total + acc) & 0xFFFFFFFF
    """
    mv = memoryview(buf)
    n = len(mv)
    total = 0
    for i in range(0, n, 4):
        b0 = mv[i]
        acc = b0 - 256 if b0 >= 128 else b0
        if i + 1 < n:
            b1 = mv[i + 1]
            s1 = b1 - 256 if b1 >= 128 else b1
            acc = ((acc * s1) & 0xFFFFFFFF)
            if acc >= 0x80000000:
                acc -= 0x100000000
        if i + 2 < n:
            b2 = mv[i + 2]
            s2 = b2 - 256 if b2 >= 128 else b2
            acc = ((acc * s2) & 0xFFFFFFFF)
            if acc >= 0x80000000:
                acc -= 0x100000000
        if i + 3 < n:
            b3 = mv[i + 3]
            d = b3 - 256 if b3 >= 128 else b3
            if d != 0:
                # ARM __divsi3 truncates toward zero
                q = abs(acc) // abs(d)
                acc = -q if (acc < 0) ^ (d < 0) else q
                acc &= 0xFFFFFFFF
                if acc >= 0x80000000:
                    acc -= 0x100000000
        total = (total + acc) & 0xFFFFFFFF
    return total


def box_data(payload: bytes, box_type: int, *, xor_seed: int | None = None) -> bytes:
    """Wrap `payload` in a Cloudcell BinaryBlob box (type 0=raw, 1=zlib, 2=xor)."""
    if box_type == BOX_RAW:
        body = payload
    elif box_type == BOX_ZLIB:
        compressed = zlib.compress(payload, level=9)
        body = struct.pack("<I", len(payload)) + compressed
    elif box_type == BOX_XOR:
        seed = secrets.randbelow(256) if xor_seed is None else (xor_seed & 0xFF)
        obf = bytes(b ^ ((seed + 3 * i) & 0xFF) for i, b in enumerate(payload))
        body = bytes([seed]) + obf
    else:
        raise BinaryBlobError(f"Unsupported Cloudcell box_type: {box_type}")

    csum = cc_checksum(body)
    return struct.pack("<II", csum, box_type) + body


MAX_UNCOMPRESSED_BYTES = 16 * 1024 * 1024


def unbox_data(blob: bytes, *, verify_checksum: bool = True) -> tuple[bytes, int]:
    """Unwrap one Cloudcell BinaryBlob box layer. Returns `(payload, box_type)`."""
    if len(blob) < 8:
        raise BinaryBlobError(f"Box too short ({len(blob)} bytes)")

    expected_csum, box_type = struct.unpack_from("<II", blob, 0)
    body = blob[8:]
    if verify_checksum:
        actual_csum = cc_checksum(body)
        if actual_csum != expected_csum:
            raise BinaryBlobError(
                f"Checksum mismatch: expected 0x{expected_csum:08x}, got 0x{actual_csum:08x}"
            )

    if box_type == BOX_RAW:
        return body, box_type

    if box_type == BOX_ZLIB:
        if len(body) < 4:
            raise BinaryBlobError("Zlib box missing uncompressed length")
        expected_len = struct.unpack_from("<I", body, 0)[0]
        if expected_len > MAX_UNCOMPRESSED_BYTES:
            raise BinaryBlobError(
                f"Zlib uncompressed length {expected_len} exceeds max {MAX_UNCOMPRESSED_BYTES}"
            )
        try:
            d = zlib.decompressobj()
            plain = d.decompress(body[4:], MAX_UNCOMPRESSED_BYTES + 1)
            if not d.eof:
                raise BinaryBlobError("Zlib stream truncated or exceeds max uncompressed limit")
            if d.unconsumed_tail:
                raise BinaryBlobError("Zlib payload exceeds max uncompressed limit")
            plain += d.flush()
        except zlib.error as exc:
            raise BinaryBlobError(f"Zlib decompression failed: {exc}") from exc
        if len(plain) != expected_len:
            raise BinaryBlobError(
                f"Zlib length mismatch: header={expected_len}, actual={len(plain)}"
            )
        return plain, box_type

    if box_type == BOX_XOR:
        if len(body) < 1:
            raise BinaryBlobError("XOR box missing seed byte")
        seed = body[0]
        plain = bytes(b ^ ((seed + 3 * i) & 0xFF) for i, b in enumerate(body[1:]))
        return plain, box_type

    raise BinaryBlobError(f"Unknown Cloudcell box_type: {box_type}")


def double_box(payload: bytes, *, xor_seed: int | None = None) -> bytes:
    """Apply the standard CC_Sync.php wire framing: BoxData(1=zlib) then BoxData(2=xor)."""
    return box_data(box_data(payload, BOX_ZLIB), BOX_XOR, xor_seed=xor_seed)


def double_unbox(blob: bytes, *, verify_checksum: bool = True) -> bytes:
    """Unwrap standard CC_Sync.php double-boxed payloads (outer XOR, inner zlib)."""
    inner, outer_type = unbox_data(blob, verify_checksum=verify_checksum)
    if outer_type not in (BOX_XOR, BOX_ZLIB, BOX_RAW):
        raise BinaryBlobError(f"Unexpected outer box type: {outer_type}")
    plain, _inner_type = unbox_data(inner, verify_checksum=verify_checksum)
    return plain


class BinaryReader:
    """Sequential reader matching CC_BinaryBlob_Class::Unpack* methods."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    @property
    def pos(self) -> int:
        return self._pos

    @property
    def remaining(self) -> int:
        return len(self._data) - self._pos

    def eof(self) -> bool:
        return self._pos >= len(self._data)

    def read_bytes(self, n: int) -> bytes:
        if n < 0 or self._pos + n > len(self._data):
            raise BinaryBlobError(
                f"Read out of bounds: need {n} bytes at offset {self._pos}/{len(self._data)}"
            )
        chunk = self._data[self._pos : self._pos + n]
        self._pos += n
        return chunk

    def read_u32(self) -> int:
        return struct.unpack("<I", self.read_bytes(4))[0]

    def read_i32(self) -> int:
        return struct.unpack("<i", self.read_bytes(4))[0]

    def read_u64(self) -> int:
        return struct.unpack("<Q", self.read_bytes(8))[0]

    def read_f64(self) -> float:
        return struct.unpack("<d", self.read_bytes(8))[0]

    def read_bool(self) -> bool:
        val = self.read_u32()
        if val >= 2:
            raise BinaryBlobError(f"Invalid Cloudcell bool value: {val}")
        return val == 1

    def read_string(self) -> str:
        length = self.read_u32()
        raw = self.read_bytes(length)
        return raw.decode("utf-8", errors="replace")

    def read_sub_blob(self) -> bytes:
        length = self.read_u32()
        return self.read_bytes(length)


class BinaryWriter:
    """Sequential writer matching CC_BinaryBlob_Class::Pack* methods."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def write_bytes(self, data: bytes) -> None:
        self._buf.extend(data)

    def write_u32(self, value: int) -> None:
        self._buf.extend(struct.pack("<I", value & 0xFFFFFFFF))

    def write_i32(self, value: int) -> None:
        self._buf.extend(struct.pack("<i", value))

    def write_u64(self, value: int) -> None:
        self._buf.extend(struct.pack("<Q", value & 0xFFFFFFFFFFFFFFFF))

    def write_f64(self, value: float) -> None:
        self._buf.extend(struct.pack("<d", value))

    def write_bool(self, value: bool) -> None:
        self.write_u32(1 if value else 0)

    def write_string(self, value: str) -> None:
        encoded = value.encode("utf-8")
        self.write_u32(len(encoded))
        self._buf.extend(encoded)

    def write_sub_blob(self, data: bytes) -> None:
        self.write_u32(len(data))
        self._buf.extend(data)

    def to_bytes(self) -> bytes:
        return bytes(self._buf)
