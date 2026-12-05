"""Cross-version Cloud Save compatibility helpers (Android v119 ZBDS <-> iOS v5.26.1 ZBIN).

Allows iOS v5.26.1 players to visit Android v119+ neighbors via Party Boat
(`SubSync 10508`) without ever altering the neighbor's native `v119.sav`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import struct
import time
import zlib
from pathlib import Path
from typing import Any

from sfp_server.cdn.sbin import (
    _OT1_FIELD_SIZES,
    _rebuild_sbin_with_patched_data,
    downgrade_sbin_v4_to_v3,
    parse_sbin_chunks,
    serialize_sbin,
)

ZBIN_MAGIC = b"ZBIN"
ZBDS_MAGIC = b"ZBDS"

# Extended ot==1 field byte sizes (includes 0x17 long string / save-specific tags)
_SAVE_OT1_SIZES: dict[int, int] = {
    **_OT1_FIELD_SIZES,
    2: 1,
    6: 4,
    7: 8,
    8: 8,
    12: 8,
    14: 4,
    16: 4,
    18: 4,
    21: 2,
    22: 4,
    23: 2,
}


def decompress_cloud_save(raw: bytes) -> bytes:
    """Decompress an iOS (`ZBIN`) or Android (`ZBDS`) cloud save into raw `SBIN` bytes."""
    if raw.startswith(ZBDS_MAGIC) and len(raw) > 8:
        gz = raw[8:]
    elif raw.startswith(ZBIN_MAGIC) and len(raw) > 4:
        gz = raw[4:]
    else:
        gz = raw

    if gz.startswith(b"\x1f\x8b"):
        return zlib.decompress(gz, 31)
    if gz[:4] == b"SBIN":
        return gz
    raise ValueError("Unsupported cloud save container header")


def compress_zbin(sbin_bytes: bytes, *, compresslevel: int = 6) -> bytes:
    """Wrap raw `SBIN` bytes in iOS `ZBIN` + gzip framing."""
    comp = zlib.compressobj(compresslevel, zlib.DEFLATED, 31)
    return ZBIN_MAGIC + comp.compress(sbin_bytes) + comp.flush()


def _read_ot1_fields(
    data: bytes | bytearray, ohdr: list[int], strs: list[str], oid: int
) -> list[tuple[str, int, int, int]]:
    """Return `(key, ftype, abs_val_off, int_or_raw_val)` for an `ot == 1` table."""
    off = ohdr[oid] >> 3
    ot = ohdr[oid] & 7
    if ot != 1 or off + 4 > len(data):
        return []
    fc, osz = struct.unpack_from("<HH", data, off)
    nxt = min(len(data), off + osz) if osz >= 4 else len(data)
    pos = 4
    out: list[tuple[str, int, int, int]] = []
    for _ in range(fc):
        if off + pos + 8 > nxt:
            break
        k_idx, ft, voff = struct.unpack_from("<HHI", data, off + pos)
        sz = _SAVE_OT1_SIZES.get(ft, 4)
        if off + voff + sz > nxt:
            break
        key = strs[k_idx] if k_idx < len(strs) else ""
        abs_off = off + voff
        if ft == 5:
            val = struct.unpack_from("<i", data, abs_off)[0]
        elif sz == 2:
            val = struct.unpack_from("<H", data, abs_off)[0]
        elif sz == 1:
            val = data[abs_off]
        elif sz == 8:
            val = struct.unpack_from("<q", data, abs_off)[0]
        else:
            val = struct.unpack_from("<I", data, abs_off)[0]
        out.append((key, ft, abs_off, val))
        pos = (voff + sz + 1) & ~1
    return out


def build_ios_meta_db_sbin_b64(
    content_md5_b64: str,
    device_name: str = "Android",
    uploaded_ts: int | None = None,
    version: int = 400,
) -> str:
    """Construct a clean `SBIN v3` `x-amz-meta-db` base64 blob matching iOS v5.26.1."""
    clean_dev = (device_name or "Android").strip()[:48] or "Android"
    ts_val = int(uploaded_ts if uploaded_ts is not None else time.time())
    strs = [
        "",
        "content-md5",
        content_md5_b64,
        "device-name",
        clean_dev,
        "uploaded",
        "version",
        "platform",
        "tiny-build",
    ]
    cdat = bytearray()
    chdr = bytearray()
    for s in strs:
        raw = s.encode("utf-8") + b"\x00"
        chdr.extend(struct.pack("<II", len(cdat), len(raw) - 1))
        cdat.extend(raw)

    # Match iOS x-amz-meta-db layout cleanly (obj[0] at DATA+4, fc=6)
    # Field offsets relative to obj[0] (DATA+4):
    #   +4:  content-md5 (ft=0x17? No, 0x0d/0x17 u16/u32 str idx -> use 0x0d u16 for full v3 compatibility)
    # Using exact SBIN v3 standard ot==1 layout (voff aligned to 2, stride cleanly packed):
    obj_body = bytearray()
    obj_body.extend(struct.pack("<HH", 6, 68))
    # 6 fields @ pos 4, 14, 24, 34, 46, 58:
    #Wait: keep offsets identical to iOS (`pos` follows `(voff + sz + 1) & ~1`):
    # Wait: use exact standard ot==1 packing with 2-byte str indices (`0x000d` / `0x0003`) & i32 (`0x0005`) / u8 (`0x0009`):
    fields: list[tuple[int, int, bytes]] = [
        (1, 0x0017, struct.pack("<H", 2)),               # content-md5 (str idx 2, matches iOS ft=23)
        (3, 0x000D, struct.pack("<H", 4)),               # device-name (str idx 4)
        (5, 0x0005, struct.pack("<i", ts_val & 0x7FFFFFFF)),  # uploaded
        (6, 0x0005, struct.pack("<i", int(version))),    # version (400)
        (7, 0x0005, struct.pack("<i", 0)),               # platform (0 = iOS)
        (8, 0x0009, struct.pack("<B", 0)),               # tiny-build (0)
    ]
    pos = 4
    tbl = bytearray()
    for k_idx, ft, val_bytes in fields:
        voff = pos + 8
        tbl.extend(struct.pack("<HHHH", k_idx, ft, voff, 0))
        tbl.extend(val_bytes)
        if (len(val_bytes) % 2) != 0:
            tbl.append(0)
        pos = len(tbl) + 4
    body = struct.pack("<HH", len(fields), pos) + bytes(tbl)
    data_buf = bytearray(b"\x00\x00\x04\x00") + body
    while (len(data_buf) % 4) != 0:
        data_buf.append(0)

    ohdr_buf = struct.pack("<I", (4 << 3) | 1)
    chunks: list[tuple[bytes, bytes]] = [
        (b"STRU", b""),
        (b"FIEL", b""),
        (b"ENUM", b""),
        (b"OHDR", ohdr_buf),
        (b"DATA", bytes(data_buf)),
        (b"CHDR", bytes(chdr)),
        (b"CDAT", bytes(cdat)),
    ]
    meta_sbin = serialize_sbin(3, chunks)
    return base64.b64encode(meta_sbin).decode("ascii")


def _extract_device_info_from_meta(orig_meta_db_b64: str | None) -> tuple[str, int | None]:
    if not orig_meta_db_b64:
        return "Android", None
    try:
        raw = base64.b64decode(orig_meta_db_b64)
        _ver, chunks = parse_sbin_chunks(raw)
        ch = {c.tag: c.payload for c in chunks}
        strs = [
            ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
            for o, ln in struct.iter_unpack("<II", ch[b"CHDR"])
        ]
        dev_name = "Android"
        if "device-name" in strs:
            di = strs.index("device-name")
            if di + 1 < len(strs) and strs[di + 1]:
                dev_name = strs[di + 1]
        return dev_name, None
    except Exception:
        return "Android", None


def convert_v119_save_to_v5261(
    raw_save: bytes,
    orig_meta_db_b64: str | None = None,
    *,
    device_name_hint: str = "",
    uploaded_ts_hint: int | None = None,
    target_version: int = 400,
) -> tuple[bytes, str]:
    """Convert an Android v119 `ZBDS` (`SBIN v4`) cloud save into iOS v5.26.1 `ZBIN` (`SBIN v3`)."""
    sbin_raw = decompress_cloud_save(raw_save)
    v3_sbin = downgrade_sbin_v4_to_v3(sbin_raw)

    ver, chunks = parse_sbin_chunks(v3_sbin)
    if ver != 3:
        raise ValueError(f"Expected SBIN v3 after downgrade, got v{ver}")
    ch = {c.tag: c.payload for c in chunks}
    strs = [
        ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
        for o, ln in struct.iter_unpack("<II", ch[b"CHDR"])
    ]
    ohdr = [val for (val,) in struct.iter_unpack("<I", ch[b"OHDR"])]
    data = bytearray(ch[b"DATA"])

    root_fields = _read_ot1_fields(data, ohdr, strs, 0)
    for k, ft, abs_off, val in root_fields:
        if k == "version" and ft == 5 and val > target_version:
            struct.pack_into("<i", data, abs_off, target_version)
        elif k == "player_data" and ft == 15 and 0 < val < len(ohdr):
            for pk, pft, p_off, pval in _read_ot1_fields(data, ohdr, strs, val):
                if pk == "player_start_version" and pft == 5 and pval > target_version:
                    struct.pack_into("<i", data, p_off, target_version)
        elif k == "version_log" and ft == 15 and 0 < val < len(ohdr):
            v_off = ohdr[val] >> 3
            v_ot = ohdr[val] & 7
            if v_ot == 2 and v_off + 8 <= len(data):
                et, cnt = struct.unpack_from("<II", data, v_off)
                if (et & 0xFFFF) in (0x000F, 0x0011) and v_off + 8 + cnt * 4 <= len(data):
                    for entry_oid in struct.unpack_from(f"<{cnt}I", data, v_off + 8):
                        if 0 < entry_oid < len(ohdr):
                            for ek, eft, e_off, eval_i in _read_ot1_fields(data, ohdr, strs, entry_oid):
                                if ek == "version" and eft == 5 and eval_i > target_version:
                                    struct.pack_into("<i", data, e_off, target_version)

    patched_v3 = _rebuild_sbin_with_patched_data(v3_sbin, bytes(data))
    zbin_bytes = compress_zbin(patched_v3)
    md5_b64 = base64.b64encode(hashlib.md5(zbin_bytes).digest()).decode("ascii")

    dev_from_meta, _ = _extract_device_info_from_meta(orig_meta_db_b64)
    final_dev = (device_name_hint or dev_from_meta or "Android").strip()
    meta_db_b64 = build_ios_meta_db_sbin_b64(
        content_md5_b64=md5_b64,
        device_name=final_dev,
        uploaded_ts=uploaded_ts_hint,
        version=target_version,
    )
    return zbin_bytes, meta_db_b64


def get_or_build_ios_compat_save(
    saves_root: Path,
    member_id: int,
    v119_save_row: dict[str, Any],
) -> tuple[Path, str, str, str]:
    """Return `(compat_sav_path, md5_hex, md5_b64, x_amz_meta_db_b64)` cached for `v119_save_row`."""
    save_dir = (saves_root / str(member_id)).resolve()
    compat_path = save_dir / "ios_compat.sav"
    meta_cache_path = save_dir / "ios_compat.meta.json"
    src_md5 = str(v119_save_row.get("md5_hex") or "")

    if compat_path.is_file() and meta_cache_path.is_file():
        try:
            cached = json.loads(meta_cache_path.read_text(encoding="utf-8"))
            if cached.get("source_md5") == src_md5 and cached.get("x-amz-meta-db"):
                return (
                    compat_path,
                    str(cached["md5_hex"]),
                    str(cached["md5_b64"]),
                    str(cached["x-amz-meta-db"]),
                )
        except Exception:
            pass

    src_path = Path(str(v119_save_row["file_path"])).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"Source v119 save missing: {src_path}")

    orig_meta_b64 = ""
    try:
        parsed = json.loads(v119_save_row.get("meta_json") or "{}")
        if isinstance(parsed, dict):
            orig_meta_b64 = str(parsed.get("x-amz-meta-db") or "")
    except Exception:
        pass

    ts_raw = v119_save_row.get("uploaded_header")
    ts_hint = int(ts_raw) if isinstance(ts_raw, str) and ts_raw.isdigit() else int(time.time())
    zbin_bytes, meta_db_b64 = convert_v119_save_to_v5261(
        src_path.read_bytes(),
        orig_meta_db_b64=orig_meta_b64,
        device_name_hint=str(v119_save_row.get("device_name") or ""),
        uploaded_ts_hint=ts_hint,
    )

    digest = hashlib.md5(zbin_bytes)
    md5_hex = digest.hexdigest()
    md5_b64 = base64.b64encode(digest.digest()).decode("ascii")

    save_dir.mkdir(parents=True, exist_ok=True)
    tmp_sav = save_dir / f".ios_compat.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    tmp_sav.write_bytes(zbin_bytes)
    os.replace(tmp_sav, compat_path)

    meta_obj = {
        "source_md5": src_md5,
        "md5_hex": md5_hex,
        "md5_b64": md5_b64,
        "x-amz-meta-db": meta_db_b64,
    }
    tmp_meta = save_dir / f".ios_compat.meta.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    tmp_meta.write_text(json.dumps(meta_obj), encoding="utf-8")
    os.replace(tmp_meta, meta_cache_path)

    return compat_path, md5_hex, md5_b64, meta_db_b64
