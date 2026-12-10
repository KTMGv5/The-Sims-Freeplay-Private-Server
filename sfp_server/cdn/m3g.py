"""Clean-room IM4M3G character model inspector, normal stripper, and submesh merger.

Supports v5.26.1 compatibility conversions for backported v119 character `.m3g` files:
- `strip_m3g_vertex_normals`: clears `VertexBuffer.normals` references on v119 character
  meshes (v5.26.1 native character models omit vertex normals).
- `merge_m3g_character_submeshes`: grafts split v119 `*_heads.m3g` / `*_naked.m3g` /
  `*_universal.m3g` submeshes into v5.26.1 `*_compilation.m3g` bundles with unified
  vertex quantization, bone-palette remapping, and valid `IndexBuffer` encodings.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from sfp_server.cdn.converter import IM4M3G_MAGIC


@dataclass
class _SkinnedMeshInfo:
    sm_idx: int
    prefix: bytes
    vb_id: int
    sub_ids: list[int]
    skel_id: int
    bi_va_id: int
    bw_va_id: int
    bone_ids: list[int]


def parse_im4m3g_objects(data: bytes) -> list[tuple[int, bytes]]:
    """Parse an `IM4M3G` buffer into a flat 1-based list of `(obj_type, payload)` tuples."""
    if not data.startswith(IM4M3G_MAGIC):
        raise ValueError(f"Expected IM4M3G header, got {data[:12]!r}")
    objs: list[tuple[int, bytes]] = []
    pos = len(IM4M3G_MAGIC)
    while pos + 9 <= len(data):
        comp = data[pos]
        total_len, _uncomp_len = struct.unpack_from("<II", data, pos + 1)
        if total_len < 13 or pos + total_len > len(data):
            raise ValueError(f"Invalid IM4M3G section length {total_len} at offset {pos}")
        sec = data[pos + 9 : pos + total_len - 4]
        if comp == 1:
            sec = zlib.decompress(sec)
        elif comp != 0:
            raise ValueError(f"Unsupported IM4M3G compression scheme {comp}")

        cur = 0
        while cur + 5 <= len(sec):
            otype = sec[cur]
            olen = struct.unpack_from("<I", sec, cur + 1)[0]
            end = cur + 5 + olen
            if end > len(sec):
                raise ValueError(f"Truncated M3G object type={otype} at section offset {cur}")
            objs.append((otype, sec[cur + 5 : end]))
            cur = end
        pos += total_len
    return objs


def build_im4m3g(objects: list[tuple[int, bytes]], *, compress: bool = False) -> bytes:
    """Serialize `(obj_type, payload)` tuples into a single-section `IM4M3G` file."""
    body = bytearray()
    for otype, payload in objects:
        body.append(otype & 0xFF)
        body.extend(struct.pack("<I", len(payload)))
        body.extend(payload)
    raw_sec = bytes(body)
    sec_payload = zlib.compress(raw_sec, level=6) if compress else raw_sec
    comp_flag = 1 if compress else 0
    total_len = 9 + len(sec_payload) + 4
    uncomp_len = len(raw_sec) if compress else total_len
    sec_hdr = struct.pack("<BII", comp_flag, total_len, uncomp_len)
    return IM4M3G_MAGIC + sec_hdr + sec_payload + b"\x00\x00\x00\x00"


def _skip_im4_object3d(od: bytes) -> tuple[int, list[int]]:
    """Parse an `IM4M3G` `Object3D` header and return `(end_offset, anim_track_ids)`."""
    if len(od) < 16:
        raise ValueError(f"IM4M3G Object3D too short ({len(od)} bytes)")
    at_cnt = struct.unpack_from("<I", od, 8)[0]
    pos = 12
    if pos + at_cnt * 4 + 4 > len(od):
        raise ValueError(f"Truncated Object3D animTracks (count={at_cnt})")
    at_ids = list(struct.unpack_from(f"<{at_cnt}I", od, pos))
    pos += at_cnt * 4
    param_cnt = struct.unpack_from("<I", od, pos)[0]
    pos += 4
    for _ in range(param_cnt):
        if pos + 8 > len(od):
            raise ValueError("Truncated Object3D userParam header")
        _pid, plen = struct.unpack_from("<II", od, pos)
        pos += 8
        if pos + plen > len(od):
            raise ValueError("Truncated Object3D userParam payload")
        pos += plen
    return pos, at_ids


def _skip_im4_node(od: bytes, pos: int) -> tuple[int, tuple[int, int] | None]:
    """Advance past `Transformable` + `Node` fields and return `(end_offset, align_refs)`."""
    if pos + 2 > len(od):
        raise ValueError("Truncated Transformable header")
    has_ct = od[pos]
    pos += 1 + (40 if has_ct else 0)
    if pos >= len(od):
        raise ValueError("Truncated Transformable general-transform flag")
    has_gt = od[pos]
    pos += 1 + (64 if has_gt else 0)
    if pos + 8 > len(od):
        raise ValueError("Truncated Node header")
    pos += 7  # enableRendering(1), enablePicking(1), alphaFactor(1), scope(4)
    has_align = od[pos]
    pos += 1
    align_refs: tuple[int, int] | None = None
    if has_align:
        if pos + 10 > len(od):
            raise ValueError("Truncated Node alignment header")
        pos += 2  # zTarget(1), yTarget(1)
        zref, yref = struct.unpack_from("<II", od, pos)
        align_refs = (zref, yref)
        pos += 8
    return pos, align_refs


def _remap_group_object_ids(od: bytes, insert_id: int, delta: int) -> bytes:
    """Shift object IDs >= ``insert_id`` by ``+delta`` inside a `Group` (type 9) payload."""
    if delta == 0:
        return od
    buf = bytearray(od)
    if len(buf) < 16:
        raise ValueError(f"Group object too short ({len(buf)} bytes)")
    at_cnt = struct.unpack_from("<I", buf, 8)[0]
    pos = 12
    if pos + at_cnt * 4 + 4 > len(buf):
        raise ValueError(f"Truncated Group animTracks (count={at_cnt})")
    for _ in range(at_cnt):
        ref = struct.unpack_from("<I", buf, pos)[0]
        if ref >= insert_id:
            struct.pack_into("<I", buf, pos, ref + delta)
        pos += 4
    param_cnt = struct.unpack_from("<I", buf, pos)[0]
    pos += 4
    for _ in range(param_cnt):
        _pid, plen = struct.unpack_from("<II", buf, pos)
        pos += 8 + plen

    has_ct = buf[pos]
    pos += 1 + (40 if has_ct else 0)
    has_gt = buf[pos]
    pos += 1 + (64 if has_gt else 0)
    pos += 7  # enableRendering, enablePicking, alphaFactor, scope
    has_align = buf[pos]
    pos += 1
    if has_align:
        pos += 2
        for _ in range(2):
            ref = struct.unpack_from("<I", buf, pos)[0]
            if ref >= insert_id:
                struct.pack_into("<I", buf, pos, ref + delta)
            pos += 4

    if pos + 4 > len(buf):
        raise ValueError("Truncated Group childCount")
    child_cnt = struct.unpack_from("<I", buf, pos)[0]
    pos += 4
    if pos + child_cnt * 4 > len(buf):
        raise ValueError(f"Truncated Group children (count={child_cnt})")
    for _ in range(child_cnt):
        cid = struct.unpack_from("<I", buf, pos)[0]
        if cid >= insert_id:
            struct.pack_into("<I", buf, pos, cid + delta)
        pos += 4
    if pos != len(buf):
        raise ValueError(f"Unexpected trailing data in Group payload ({pos} != {len(buf)})")
    return bytes(buf)


def _group_name(payload: bytes) -> str:
    if len(payload) < 16:
        return ""
    at_cnt = struct.unpack_from("<I", payload, 8)[0]
    pos = 12 + at_cnt * 4
    if pos + 4 > len(payload):
        return ""
    param_cnt = struct.unpack_from("<I", payload, pos)[0]
    pos += 4
    for _ in range(param_cnt):
        if pos + 8 > len(payload):
            return ""
        pid, plen = struct.unpack_from("<II", payload, pos)
        pos += 8
        if pos + plen > len(payload):
            return ""
        if pid == 0:
            return payload[pos : pos + plen].decode("ascii", errors="replace").rstrip("\x00")
        pos += plen
    return ""


def _extract_skinned_mesh(objects: list[tuple[int, bytes]]) -> _SkinnedMeshInfo:
    for idx, (ot, od) in enumerate(objects):
        if ot != 16:
            continue
        obj_end, _at_ids = _skip_im4_object3d(od)
        node_end, _align = _skip_im4_node(od, obj_end)
        if node_end + 8 > len(od):
            raise ValueError(f"Malformed SkinnedMesh header in object#{idx + 1}")
        prefix = od[:node_end]
        vb_id, sub_cnt = struct.unpack_from("<II", od, node_end)
        rem_off = node_end + 8 + sub_cnt * 4
        if rem_off + 16 > len(od):
            raise ValueError(f"Truncated SkinnedMesh submesh table in object#{idx + 1}")
        sub_ids = list(struct.unpack_from(f"<{sub_cnt}I", od, node_end + 8))
        skel_id, bi_va_id, bw_va_id, bone_cnt = struct.unpack_from("<IIII", od, rem_off)
        if rem_off + 16 + bone_cnt * 4 > len(od):
            raise ValueError(f"Truncated SkinnedMesh bone table in object#{idx + 1}")
        bone_ids = list(struct.unpack_from(f"<{bone_cnt}I", od, rem_off + 16))
        return _SkinnedMeshInfo(
            sm_idx=idx,
            prefix=prefix,
            vb_id=vb_id,
            sub_ids=sub_ids,
            skel_id=skel_id,
            bi_va_id=bi_va_id,
            bw_va_id=bw_va_id,
            bone_ids=bone_ids,
        )
    raise ValueError("No SkinnedMesh (type 16) object found in IM4M3G")


def _pack_skinned_mesh(sm: _SkinnedMeshInfo) -> bytes:
    return (
        sm.prefix
        + struct.pack("<II", sm.vb_id, len(sm.sub_ids))
        + struct.pack(f"<{len(sm.sub_ids)}I", *sm.sub_ids)
        + struct.pack("<IIII", sm.skel_id, sm.bi_va_id, sm.bw_va_id, len(sm.bone_ids))
        + struct.pack(f"<{len(sm.bone_ids)}I", *sm.bone_ids)
    )


def _decode_vertex_arrays(
    objects: list[tuple[int, bytes]],
    sm: _SkinnedMeshInfo,
) -> tuple[
    list[tuple[float, float, float]],
    list[tuple[float, float]],
    list[tuple[int, int, int, int]],
    list[tuple[int, int, int, int]],
    int,
    int,
]:
    """Decode `positions`, `uv0`, `blendIndices`, `blendWeights` from a `SkinnedMesh`."""
    vb_od = objects[sm.vb_id - 1][1]
    if len(vb_od) < 72:
        raise ValueError(f"VertexBuffer#{sm.vb_id} length {len(vb_od)} < 72")
    pos_va_id = struct.unpack_from("<I", vb_od, 20)[0]
    pb = struct.unpack_from("<3f", vb_od, 24)
    ps = struct.unpack_from("<f", vb_od, 36)[0]
    uv_va_id = struct.unpack_from("<I", vb_od, 52)[0]
    ub = struct.unpack_from("<3f", vb_od, 56)
    us = struct.unpack_from("<f", vb_od, 68)[0]

    pos_od = objects[pos_va_id - 1][1]
    uv_od = objects[uv_va_id - 1][1]
    bi_od = objects[sm.bi_va_id - 1][1]
    bw_od = objects[sm.bw_va_id - 1][1]

    vcnt = struct.unpack_from("<H", pos_od, 19)[0]
    if pos_od[16] != 2 or pos_od[17] != 3:
        raise ValueError(f"Unsupported position VA format ({pos_od[16]}, {pos_od[17]})")
    if uv_od[16] != 2 or uv_od[17] != 2:
        raise ValueError(f"Unsupported UV VA format ({uv_od[16]}, {uv_od[17]})")
    if bi_od[16] != 1 or bi_od[17] != 4 or bw_od[16] != 1 or bw_od[17] != 4:
        raise ValueError("Unsupported blend VA format")

    pos_raw = struct.iter_unpack("<hhh", pos_od[21 : 21 + vcnt * 6])
    positions = [(pb[0] + x * ps, pb[1] + y * ps, pb[2] + z * ps) for x, y, z in pos_raw]

    uv_raw = struct.iter_unpack("<hh", uv_od[21 : 21 + vcnt * 4])
    uvs = [(ub[0] + u * us, ub[1] + v * us) for u, v in uv_raw]

    bis = list(struct.iter_unpack("<BBBB", bi_od[21 : 21 + vcnt * 4]))
    bws = list(struct.iter_unpack("<BBBB", bw_od[21 : 21 + vcnt * 4]))
    return positions, uvs, bis, bws, pos_va_id, uv_va_id


def _encode_va(header_prefix: bytes, comp_size: int, comp_cnt: int, enc: int, raw_data: bytes, vcnt: int) -> bytes:
    return header_prefix[:16] + struct.pack("<BBBH", comp_size, comp_cnt, enc, vcnt) + raw_data


def _parse_submesh(od: bytes) -> tuple[str, int, int]:
    pos, _at_ids = _skip_im4_object3d(od)
    if pos + 8 > len(od):
        raise ValueError(f"Submesh object too short ({len(od)} bytes)")
    ib_id, app_id = struct.unpack_from("<II", od, pos)
    name = _group_name(od)
    return name, ib_id, app_id


def _pack_submesh(name: str, ib_id: int, app_id: int) -> bytes:
    nb = name.encode("ascii")
    return (
        b"\x00" * 12
        + struct.pack("<III", 1, 0, len(nb))
        + nb
        + struct.pack("<II", ib_id, app_id)
    )


def _decode_index_buffer(od: bytes) -> list[int]:
    if len(od) < 25:
        raise ValueError("IndexBuffer too short")
    enc = od[16]
    icnt = struct.unpack_from("<I", od, 17)[0]
    if enc == 0x81:
        return list(struct.unpack_from(f"<{icnt}B", od, 21))
    if enc == 0x82:
        return list(struct.unpack_from(f"<{icnt}H", od, 21))
    if enc == 0x80:
        return list(struct.unpack_from(f"<{icnt}I", od, 21))
    raise ValueError(f"Unsupported IndexBuffer encoding 0x{enc:02x}")


def _pack_index_buffer(indices: list[int]) -> bytes:
    max_idx = max(indices) if indices else 0
    icnt = len(indices)
    tri_cnt = icnt // 3
    if max_idx <= 0xFF:
        enc = 0x81
        body = struct.pack(f"<{icnt}B", *indices)
    elif max_idx <= 0xFFFF:
        enc = 0x82
        body = struct.pack(f"<{icnt}H", *indices)
    else:
        enc = 0x80
        body = struct.pack(f"<{icnt}I", *indices)
    return (b"\x00" * 16) + struct.pack("<BI", enc, icnt) + body + struct.pack("<I", tri_cnt)


def _quantize_bias_scale_3d(pts: list[tuple[float, float, float]]) -> tuple[tuple[float, float, float], float, bytes]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    mins = (min(xs), min(ys), min(zs))
    maxs = (max(xs), max(ys), max(zs))
    bias = tuple((lo + hi) * 0.5 for lo, hi in zip(mins, maxs))
    half_span = max(max((hi - lo) * 0.5 for lo, hi in zip(mins, maxs)), 1e-6)
    scale = half_span / 32760.0
    inv = 1.0 / scale
    buf = bytearray()
    for x, y, z in pts:
        qx = max(-32767, min(32767, int(round((x - bias[0]) * inv))))
        qy = max(-32767, min(32767, int(round((y - bias[1]) * inv))))
        qz = max(-32767, min(32767, int(round((z - bias[2]) * inv))))
        buf.extend(struct.pack("<hhh", qx, qy, qz))
    return (float(bias[0]), float(bias[1]), float(bias[2])), float(scale), bytes(buf)


def _quantize_bias_scale_2d(pts: list[tuple[float, float]]) -> tuple[tuple[float, float, float], float, bytes]:
    us = [p[0] for p in pts]
    vs = [p[1] for p in pts]
    mins = (min(us), min(vs))
    maxs = (max(us), max(vs))
    bias = ((mins[0] + maxs[0]) * 0.5, (mins[1] + maxs[1]) * 0.5, 0.0)
    half_span = max(max((hi - lo) * 0.5 for lo, hi in zip(mins, maxs)), 1e-6)
    scale = half_span / 32760.0
    inv = 1.0 / scale
    buf = bytearray()
    for u, v in pts:
        qu = max(-32767, min(32767, int(round((u - bias[0]) * inv))))
        qv = max(-32767, min(32767, int(round((v - bias[1]) * inv))))
        buf.extend(struct.pack("<hh", qu, qv))
    return (float(bias[0]), float(bias[1]), 0.0), float(scale), bytes(buf)


def strip_m3g_vertex_normals(data: bytes) -> bytes:
    """Replace `VertexBuffer.normals` references with opaque-white `colors` VertexArrays.

    Modern v119 character `.m3g` models carry an `int8x3` normal `VertexArray` while
    v5.26.1 native character `.m3g` files omit normals and use an opaque white `RGBA`
    color `VertexArray`. Zeroing `normals` alone leaves the normal `VertexArray` as an
    unreferenced root object, causing `SIMS3_UNIVERSAL` (`Loader::load`) to treat the
    orphan `VertexArray` as `roots[0]` instead of the scene `Group` and skip rendering.
    """
    if not data.startswith(IM4M3G_MAGIC):
        return data
    objects = list(parse_im4m3g_objects(data))
    changed = False
    for idx, (otype, payload) in enumerate(objects):
        if otype != 21:
            continue
        vb_pos, _ = _skip_im4_object3d(payload)
        if len(payload) < vb_pos + 32:
            continue
        pos_id = struct.unpack_from("<I", payload, vb_pos + 4)[0]
        norm_id, color_id = struct.unpack_from("<II", payload, vb_pos + 24)
        if norm_id == 0:
            continue

        vcnt = 0
        if 1 <= pos_id <= len(objects) and objects[pos_id - 1][0] == 20:
            pos_va_pos, _ = _skip_im4_object3d(objects[pos_id - 1][1])
            vcnt = struct.unpack_from("<H", objects[pos_id - 1][1], pos_va_pos + 3)[0]
        elif 1 <= norm_id <= len(objects) and objects[norm_id - 1][0] == 20:
            norm_va_pos, _ = _skip_im4_object3d(objects[norm_id - 1][1])
            vcnt = struct.unpack_from("<H", objects[norm_id - 1][1], norm_va_pos + 3)[0]

        buf = bytearray(payload)
        if color_id == 0 and 1 <= norm_id <= len(objects) and objects[norm_id - 1][0] == 20:
            white_raw = b"\xff\xff\xff\xff" * vcnt
            objects[norm_id - 1] = (20, _encode_va(objects[norm_id - 1][1], 1, 4, 0, white_raw, vcnt))
            struct.pack_into("<II", buf, vb_pos + 24, 0, norm_id)
            objects[idx] = (21, bytes(buf))
            changed = True
        elif color_id == norm_id:
            struct.pack_into("<I", buf, vb_pos + 24, 0)
            objects[idx] = (21, bytes(buf))
            changed = True
    if not changed:
        return data
    out = build_im4m3g(objects, compress=False)
    ref_errors = validate_im4m3g_references(out)
    if ref_errors:
        raise ValueError(f"Stripped IM4M3G failed reference validation: {ref_errors[0]}")
    return out


_NODE_TYPES = {5, 9, 12, 14, 15, 16, 18, 22}


def validate_im4m3g_references(data: bytes) -> list[str]:
    """Validate backward-only refs, VertexArray counts, and single-Node root in `IM4M3G`."""
    objects = parse_im4m3g_objects(data)
    errors: list[str] = []
    referenced: set[int] = set()
    vb_pos_va: dict[int, int] = {}

    def _va_vcnt(va_id: int) -> int | None:
        if not (1 <= va_id <= len(objects)):
            return None
        vot, vod = objects[va_id - 1]
        if vot != 20:
            return None
        vpos, _ = _skip_im4_object3d(vod)
        if vpos + 5 > len(vod):
            return None
        return struct.unpack_from("<H", vod, vpos + 3)[0]

    def _check_ref(src: str, ref_id: int, oid: int, expected_types: set[int]) -> None:
        if ref_id == 0:
            return
        if not (1 <= ref_id < oid):
            errors.append(f"{src}: non-backward or out-of-range ref #{ref_id} (oid={oid})")
            return
        referenced.add(ref_id)
        actual = objects[ref_id - 1][0]
        if actual not in expected_types:
            errors.append(
                f"{src}: ref #{ref_id} has type {actual}, expected {sorted(expected_types)}"
            )

    for idx, (ot, od) in enumerate(objects):
        oid = idx + 1
        try:
            if ot == 3:  # Appearance
                pos, at_ids = _skip_im4_object3d(od)
                for aid in at_ids:
                    _check_ref(f"Appearance#{oid}.animTrack", aid, oid, {2})
                if pos + 21 > len(od):
                    errors.append(f"Appearance#{oid}: truncated payload ({len(od)} < {pos + 21})")
                    continue
                cm, fog, pm, mat, tcnt = struct.unpack_from("<IIIII", od, pos + 1)
                _check_ref(f"Appearance#{oid}.compositingMode", cm, oid, {6})
                _check_ref(f"Appearance#{oid}.fog", fog, oid, {7})
                _check_ref(f"Appearance#{oid}.polygonMode", pm, oid, {8})
                _check_ref(f"Appearance#{oid}.material", mat, oid, {13})
                if pos + 21 + tcnt * 4 > len(od):
                    errors.append(f"Appearance#{oid}: truncated texture table (tcnt={tcnt})")
                    continue
                for tid in struct.unpack_from(f"<{tcnt}I", od, pos + 21):
                    _check_ref(f"Appearance#{oid}.texture", tid, oid, {17})

            elif ot == 9:  # Group
                pos, at_ids = _skip_im4_object3d(od)
                for aid in at_ids:
                    _check_ref(f"Group#{oid}.animTrack", aid, oid, {2})
                pos, align_refs = _skip_im4_node(od, pos)
                if align_refs is not None:
                    _check_ref(f"Group#{oid}.zRef", align_refs[0], oid, _NODE_TYPES)
                    _check_ref(f"Group#{oid}.yRef", align_refs[1], oid, _NODE_TYPES)
                if pos + 4 > len(od):
                    errors.append(f"Group#{oid}: missing childCount")
                    continue
                child_cnt = struct.unpack_from("<I", od, pos)[0]
                pos += 4
                if pos + child_cnt * 4 > len(od):
                    errors.append(f"Group#{oid}: truncated child table (count={child_cnt})")
                    continue
                for cid in struct.unpack_from(f"<{child_cnt}I", od, pos):
                    _check_ref(f"Group#{oid}.child", cid, oid, _NODE_TYPES)
                pos += child_cnt * 4
                if pos != len(od):
                    errors.append(f"Group#{oid}: trailing bytes ({pos} != {len(od)})")

            elif ot in (14, 16):  # Mesh / SkinnedMesh
                label = "SkinnedMesh" if ot == 16 else "Mesh"
                pos, at_ids = _skip_im4_object3d(od)
                for aid in at_ids:
                    _check_ref(f"{label}#{oid}.animTrack", aid, oid, {2})
                pos, align_refs = _skip_im4_node(od, pos)
                if align_refs is not None:
                    _check_ref(f"{label}#{oid}.zRef", align_refs[0], oid, _NODE_TYPES)
                    _check_ref(f"{label}#{oid}.yRef", align_refs[1], oid, _NODE_TYPES)
                if pos + 8 > len(od):
                    errors.append(f"{label}#{oid}: truncated mesh header")
                    continue
                vb_id, sub_cnt = struct.unpack_from("<II", od, pos)
                pos += 8
                _check_ref(f"{label}#{oid}.vb", vb_id, oid, {21})
                if pos + sub_cnt * 4 > len(od):
                    errors.append(f"{label}#{oid}: truncated submesh table (count={sub_cnt})")
                    continue
                for sid in struct.unpack_from(f"<{sub_cnt}I", od, pos):
                    _check_ref(f"{label}#{oid}.submesh", sid, oid, {100})
                pos += sub_cnt * 4
                if ot == 16:
                    if pos + 16 > len(od):
                        errors.append(f"SkinnedMesh#{oid}: truncated skeleton header")
                        continue
                    skel_id, bi_id, bw_id, bone_cnt = struct.unpack_from("<IIII", od, pos)
                    pos += 16
                    _check_ref(f"SkinnedMesh#{oid}.skeleton", skel_id, oid, {9})
                    _check_ref(f"SkinnedMesh#{oid}.blendIndices", bi_id, oid, {20})
                    _check_ref(f"SkinnedMesh#{oid}.blendWeights", bw_id, oid, {20})
                    pos_va_id = vb_pos_va.get(vb_id, 0)
                    pos_vcnt = _va_vcnt(pos_va_id) if pos_va_id else None
                    if pos_vcnt is not None:
                        for va_label, va_id in (("blendIndices", bi_id), ("blendWeights", bw_id)):
                            vcnt = _va_vcnt(va_id) if va_id else None
                            if vcnt is not None and vcnt != pos_vcnt:
                                errors.append(
                                    f"SkinnedMesh#{oid}.{va_label} vcnt {vcnt} != positions vcnt {pos_vcnt}"
                                )
                    if pos + bone_cnt * 4 > len(od):
                        errors.append(f"SkinnedMesh#{oid}: truncated bone table (count={bone_cnt})")
                        continue
                    for bid in struct.unpack_from(f"<{bone_cnt}I", od, pos):
                        _check_ref(f"SkinnedMesh#{oid}.bone", bid, oid, {9})

            elif ot == 21:  # VertexBuffer
                pos, at_ids = _skip_im4_object3d(od)
                for aid in at_ids:
                    _check_ref(f"VertexBuffer#{oid}.animTrack", aid, oid, {2})
                if pos + 36 > len(od):
                    errors.append(f"VertexBuffer#{oid}: truncated header ({len(od)} < {pos + 36})")
                    continue
                pos_va_id = struct.unpack_from("<I", od, pos + 4)[0]
                norm_va_id, color_va_id, tc_cnt = struct.unpack_from("<III", od, pos + 24)
                vb_pos_va[oid] = pos_va_id
                _check_ref(f"VertexBuffer#{oid}.positions", pos_va_id, oid, {20})
                _check_ref(f"VertexBuffer#{oid}.normals", norm_va_id, oid, {20})
                _check_ref(f"VertexBuffer#{oid}.colors", color_va_id, oid, {20})
                uv_va_id = 0
                if tc_cnt != 0:
                    if pos + 40 > len(od):
                        errors.append(f"VertexBuffer#{oid}: missing texcoord0 id")
                        continue
                    uv_va_id = struct.unpack_from("<I", od, pos + 36)[0]
                    _check_ref(f"VertexBuffer#{oid}.texcoord0", uv_va_id, oid, {20})
                pos_vcnt = _va_vcnt(pos_va_id) if pos_va_id else None
                if pos_vcnt is not None:
                    for va_label, va_id in (
                        ("normals", norm_va_id),
                        ("colors", color_va_id),
                        ("texcoord0", uv_va_id),
                    ):
                        vcnt = _va_vcnt(va_id) if va_id else None
                        if vcnt is not None and vcnt != pos_vcnt:
                            errors.append(
                                f"VertexBuffer#{oid}.{va_label} vcnt {vcnt} != positions vcnt {pos_vcnt}"
                            )

            elif ot == 100:  # Submesh
                pos, at_ids = _skip_im4_object3d(od)
                for aid in at_ids:
                    _check_ref(f"Submesh#{oid}.animTrack", aid, oid, {2})
                if pos + 8 > len(od):
                    errors.append(f"Submesh#{oid}: truncated payload")
                    continue
                ib_id, app_id = struct.unpack_from("<II", od, pos)
                _check_ref(f"Submesh#{oid}.indexBuffer", ib_id, oid, {101})
                _check_ref(f"Submesh#{oid}.appearance", app_id, oid, {3})
        except (ValueError, struct.error, IndexError) as exc:
            errors.append(f"Object#{oid}(type={ot}): {exc}")

    if objects:
        roots = [
            i + 1
            for i, (ot, _) in enumerate(objects)
            if ot != 0 and (i + 1) not in referenced
        ]
        if len(roots) != 1:
            root_desc = [(r, objects[r - 1][0]) for r in roots[:5]]
            errors.append(f"Expected 1 root object, found {len(roots)}: {root_desc}")
        elif objects[roots[0] - 1][0] not in _NODE_TYPES:
            errors.append(
                f"Root object #{roots[0]} has non-Node type {objects[roots[0] - 1][0]}"
            )

    return errors


def merge_m3g_character_submeshes(
    base_bytes: bytes,
    donor_specs: list[tuple[bytes, dict[str, tuple[str, str | None]]]],
) -> bytes:
    """Merge selected `Submesh` geometries from donor `.m3g` files into a base character `.m3g`.

    Each entry in `donor_specs` is `(donor_bytes, {src_submesh_name: (dst_submesh_name, optional_app_name)})`.
    Inserts grafted objects strictly BEFORE `SkinnedMesh` so all `IM4M3G` object
    references remain backward-only, remaps post-`SkinnedMesh` `Group` IDs, clears
    `VertexBuffer.normals`, and validates the resulting reference graph.
    """
    objects = parse_im4m3g_objects(base_bytes)
    sm = _extract_skinned_mesh(objects)
    insert_idx = sm.sm_idx
    insert_id = sm.sm_idx + 1

    group_id_to_name: dict[int, str] = {}
    group_name_to_id: dict[str, int] = {}
    existing_sub_names: set[str] = set()
    for idx, (ot, od) in enumerate(objects):
        oid = idx + 1
        if ot == 9 and oid < insert_id:
            nm = _group_name(od)
            group_id_to_name[oid] = nm
            if nm and nm not in group_name_to_id:
                group_name_to_id[nm] = oid
        elif ot == 100:
            sname, _ib, _ap = _parse_submesh(od)
            if sname:
                existing_sub_names.add(sname)

    positions, uvs, bis, bws, pos_va_id, uv_va_id = _decode_vertex_arrays(objects, sm)
    active_bones = list(sm.bone_ids)
    bone_name_to_slot: dict[str, int] = {}
    for slot, gid in enumerate(active_bones):
        bname = group_id_to_name.get(gid, "")
        if bname and bname not in bone_name_to_slot:
            bone_name_to_slot[bname] = slot

    inserted_objs: list[tuple[int, bytes]] = []
    added_submesh_ids: list[int] = []
    for donor_bytes, submesh_map in donor_specs:
        d_objs = parse_im4m3g_objects(donor_bytes)
        d_sm = _extract_skinned_mesh(d_objs)
        d_group_names = {
            (i + 1): _group_name(od) for i, (ot, od) in enumerate(d_objs) if ot == 9
        }
        d_bone_names = [d_group_names.get(gid, "") for gid in d_sm.bone_ids]
        d_pos, d_uv, d_bi, d_bw, _pva, _uva = _decode_vertex_arrays(d_objs, d_sm)

        d_sub_by_name: dict[str, tuple[int, int]] = {}
        for sid in d_sm.sub_ids:
            ot, od = d_objs[sid - 1]
            if ot == 100:
                sn, ib_id, app_id = _parse_submesh(od)
                if sn:
                    d_sub_by_name[sn] = (ib_id, app_id)

        for src_name, (dst_name, _app_override) in submesh_map.items():
            if dst_name in existing_sub_names or src_name not in d_sub_by_name:
                continue
            ib_id, app_id = d_sub_by_name[src_name]
            d_indices = _decode_index_buffer(d_objs[ib_id - 1][1])
            used_verts = sorted(set(d_indices))
            if not used_verts:
                continue

            vert_base = len(positions)
            vmap: dict[int, int] = {}
            for local_i, old_v in enumerate(used_verts):
                vmap[old_v] = vert_base + local_i
                positions.append(d_pos[old_v])
                uvs.append(d_uv[old_v])
                old_bi = d_bi[old_v]
                old_bw = d_bw[old_v]
                new_bi = [0, 0, 0, 0]
                for k in range(4):
                    if old_bw[k] == 0:
                        continue
                    slot = old_bi[k]
                    bname = d_bone_names[slot] if slot < len(d_bone_names) else ""
                    if bname not in bone_name_to_slot:
                        if bname not in group_name_to_id:
                            raise ValueError(
                                f"Donor bone {bname!r} for submesh {src_name!r} absent from base skeleton"
                            )
                        new_slot = len(active_bones)
                        active_bones.append(group_name_to_id[bname])
                        bone_name_to_slot[bname] = new_slot
                    new_bi[k] = bone_name_to_slot[bname]
                bis.append((new_bi[0], new_bi[1], new_bi[2], new_bi[3]))
                bws.append(old_bw)

            new_indices = [vmap[i] for i in d_indices]
            new_ib_od = _pack_index_buffer(new_indices)

            # Insert IndexBuffer, Appearance (+ CompositingMode/PolygonMode), and Submesh BEFORE SkinnedMesh
            new_ib_id = insert_id + len(inserted_objs)
            inserted_objs.append((101, new_ib_od))

            if app_id != 0:
                d_app_od = d_objs[app_id - 1][1]
                d_app_pos, _ = _skip_im4_object3d(d_app_od)
                if len(d_app_od) < d_app_pos + 21:
                    raise ValueError(f"Donor Appearance#{app_id} too short ({len(d_app_od)})")
                d_cm_id, d_fog_id, d_pm_id, d_mat_id, d_tex_cnt = struct.unpack_from(
                    "<IIIII", d_app_od, d_app_pos + 1
                )
                if d_fog_id != 0 or d_mat_id != 0 or d_tex_cnt != 0:
                    raise ValueError(
                        f"Donor Appearance#{app_id} has unsupported refs "
                        f"(fog={d_fog_id}, mat={d_mat_id}, tex_cnt={d_tex_cnt})"
                    )
                app_buf = bytearray(d_app_od)
                if d_cm_id != 0:
                    new_cm_id = insert_id + len(inserted_objs)
                    inserted_objs.append((6, d_objs[d_cm_id - 1][1]))
                    struct.pack_into("<I", app_buf, d_app_pos + 1, new_cm_id)
                if d_pm_id != 0:
                    new_pm_id = insert_id + len(inserted_objs)
                    inserted_objs.append((8, d_objs[d_pm_id - 1][1]))
                    struct.pack_into("<I", app_buf, d_app_pos + 9, new_pm_id)
                new_app_id = insert_id + len(inserted_objs)
                inserted_objs.append((3, bytes(app_buf)))
            else:
                new_app_id = 0

            new_sub_id = insert_id + len(inserted_objs)
            inserted_objs.append((100, _pack_submesh(dst_name, new_ib_id, new_app_id)))
            added_submesh_ids.append(new_sub_id)
            existing_sub_names.add(dst_name)

    total_verts = len(positions)
    if total_verts > 0xFFFF:
        raise ValueError(f"Merged vertex count {total_verts} exceeds IM4M3G uint16 limit")

    # Re-quantize positions & UVs and update the 4 VertexArrays + VertexBuffer (all precede SkinnedMesh)
    pb, ps, pos_raw = _quantize_bias_scale_3d(positions)
    ub, us, uv_raw = _quantize_bias_scale_2d(uvs)
    bi_raw = b"".join(struct.pack("<BBBB", *row) for row in bis)
    bw_raw = b"".join(struct.pack("<BBBB", *row) for row in bws)

    objects[pos_va_id - 1] = (20, _encode_va(objects[pos_va_id - 1][1], 2, 3, 0, pos_raw, total_verts))
    objects[uv_va_id - 1] = (20, _encode_va(objects[uv_va_id - 1][1], 2, 2, 0, uv_raw, total_verts))
    objects[sm.bi_va_id - 1] = (20, _encode_va(objects[sm.bi_va_id - 1][1], 1, 4, 0, bi_raw, total_verts))
    objects[sm.bw_va_id - 1] = (20, _encode_va(objects[sm.bw_va_id - 1][1], 1, 4, 0, bw_raw, total_verts))

    vb_buf = bytearray(objects[sm.vb_id - 1][1])
    norm_va_id, col_va_id = struct.unpack_from("<II", vb_buf, 40)
    color_va_id = col_va_id if col_va_id != 0 else norm_va_id
    if color_va_id != 0:
        white_raw = b"\xff\xff\xff\xff" * total_verts
        objects[color_va_id - 1] = (
            20,
            _encode_va(objects[color_va_id - 1][1], 1, 4, 0, white_raw, total_verts),
        )
    new_norm_va_id = 0
    if (
        norm_va_id != 0
        and col_va_id != 0
        and norm_va_id != col_va_id
        and 1 <= norm_va_id <= len(objects)
        and objects[norm_va_id - 1][0] == 20
    ):
        neutral_normals = b"\x00\x7f\x00" * total_verts
        objects[norm_va_id - 1] = (
            20,
            _encode_va(objects[norm_va_id - 1][1], 1, 3, 0, neutral_normals, total_verts),
        )
        new_norm_va_id = norm_va_id
    struct.pack_into("<3ffII", vb_buf, 24, pb[0], pb[1], pb[2], ps, new_norm_va_id, color_va_id)
    struct.pack_into("<3ff", vb_buf, 56, ub[0], ub[1], ub[2], us)
    objects[sm.vb_id - 1] = (21, bytes(vb_buf))

    sm.sub_ids.extend(added_submesh_ids)
    sm.bone_ids = active_bones

    delta = len(inserted_objs)
    tail_objs: list[tuple[int, bytes]] = []
    for ot, od in objects[insert_idx + 1 :]:
        if delta > 0:
            if ot != 9:
                raise ValueError(f"Unexpected post-SkinnedMesh object type {ot} during ID remap")
            od = _remap_group_object_ids(od, insert_id, delta)
        tail_objs.append((ot, od))

    new_objects = objects[:insert_idx] + inserted_objs + [(16, _pack_skinned_mesh(sm))] + tail_objs

    # Strip normals on any remaining VertexBuffers and verify backward-only references
    out = strip_m3g_vertex_normals(build_im4m3g(new_objects, compress=False))
    ref_errors = validate_im4m3g_references(out)
    if ref_errors:
        raise ValueError(f"Merged IM4M3G failed reference validation: {ref_errors[0]}")
    return out
