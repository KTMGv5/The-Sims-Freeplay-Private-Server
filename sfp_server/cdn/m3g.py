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
    node_hdr: bytes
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
    sec_hdr = struct.pack("<BII", comp_flag, total_len, len(raw_sec))
    return IM4M3G_MAGIC + sec_hdr + sec_payload + b"\x00\x00\x00\x00"


def _group_name(payload: bytes) -> str:
    if len(payload) < 24:
        return ""
    param_cnt = struct.unpack_from("<I", payload, 12)[0]
    if param_cnt < 1:
        return ""
    nlen = struct.unpack_from("<I", payload, 20)[0]
    if 24 + nlen > len(payload):
        return ""
    return payload[24 : 24 + nlen].decode("ascii", errors="replace").rstrip("\x00")


def _extract_skinned_mesh(objects: list[tuple[int, bytes]]) -> _SkinnedMeshInfo:
    for idx, (ot, od) in enumerate(objects):
        if ot != 16:
            continue
        if len(od) < 25:
            raise ValueError(f"SkinnedMesh object#{idx + 1} too short ({len(od)} bytes)")
        nul = od.find(b"\x00", 24)
        if nul < 0 or nul + 1 + 9 + 8 > len(od):
            raise ValueError(f"Malformed SkinnedMesh name/header in object#{idx + 1}")
        prefix = od[: nul + 1]
        tail = od[nul + 1 :]
        node_hdr = tail[:9]
        vb_id, sub_cnt = struct.unpack_from("<II", tail, 9)
        rem_off = 9 + 8 + sub_cnt * 4
        if rem_off + 16 > len(tail):
            raise ValueError(f"Truncated SkinnedMesh submesh table in object#{idx + 1}")
        sub_ids = list(struct.unpack_from(f"<{sub_cnt}I", tail, 17))
        skel_id, bi_va_id, bw_va_id, bone_cnt = struct.unpack_from("<IIII", tail, rem_off)
        if rem_off + 16 + bone_cnt * 4 > len(tail):
            raise ValueError(f"Truncated SkinnedMesh bone table in object#{idx + 1}")
        bone_ids = list(struct.unpack_from(f"<{bone_cnt}I", tail, rem_off + 16))
        return _SkinnedMeshInfo(
            sm_idx=idx,
            prefix=prefix,
            node_hdr=node_hdr,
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
        + sm.node_hdr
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
    if len(od) < 24:
        raise ValueError(f"Submesh object too short ({len(od)} bytes)")
    param_cnt = struct.unpack_from("<I", od, 12)[0]
    if param_cnt == 0:
        ib_id, app_id = struct.unpack_from("<II", od, 16)
        return "", ib_id, app_id
    nlen = struct.unpack_from("<I", od, 20)[0]
    name_end = 24 + nlen
    if name_end + 8 > len(od):
        raise ValueError("Submesh name length exceeds payload")
    name = od[24:name_end].decode("ascii", errors="replace").rstrip("\x00")
    ib_id, app_id = struct.unpack_from("<II", od, name_end)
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
    """Clear `VertexBuffer.normals` object references (`u32[10] = 0`) in an `IM4M3G` file.

    Modern v119 character `.m3g` models include extra `int8x3` normal arrays that
    v5.26.1's native character `.m3g` files do not use.
    """
    if not data.startswith(IM4M3G_MAGIC):
        return data
    objects = parse_im4m3g_objects(data)
    changed = False
    new_objs: list[tuple[int, bytes]] = []
    for otype, payload in objects:
        if otype == 21 and len(payload) >= 44:
            norm_id = struct.unpack_from("<I", payload, 40)[0]
            if norm_id != 0:
                buf = bytearray(payload)
                struct.pack_into("<I", buf, 40, 0)
                payload = bytes(buf)
                changed = True
        new_objs.append((otype, payload))
    if not changed:
        return data
    return build_im4m3g(new_objs, compress=False)


def merge_m3g_character_submeshes(
    base_bytes: bytes,
    donor_specs: list[tuple[bytes, dict[str, tuple[str, str | None]]]],
) -> bytes:
    """Merge selected `Submesh` geometries from donor `.m3g` files into a base character `.m3g`.

    Each entry in `donor_specs` is `(donor_bytes, {src_submesh_name: (dst_submesh_name, optional_app_name)})`.
    Also clears `VertexBuffer.normals` (`norm = 0`) for v5.26.1 compatibility.
    """
    objects = parse_im4m3g_objects(base_bytes)
    sm = _extract_skinned_mesh(objects)

    group_id_to_name: dict[int, str] = {}
    group_name_to_id: dict[str, int] = {}
    existing_sub_names: set[str] = set()
    for idx, (ot, od) in enumerate(objects):
        oid = idx + 1
        if ot == 9:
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

            # Append IndexBuffer, Appearance (with optional CompositingMode/PolygonMode), and Submesh
            new_ib_id = len(objects) + 1
            objects.append((101, new_ib_od))

            if app_id != 0:
                d_app_od = d_objs[app_id - 1][1]
                if len(d_app_od) < 28:
                    raise ValueError(f"Donor Appearance#{app_id} too short ({len(d_app_od)})")
                d_cm_id = struct.unpack_from("<I", d_app_od, len(d_app_od) - 20)[0]
                d_pm_id = struct.unpack_from("<I", d_app_od, len(d_app_od) - 12)[0]
                app_buf = bytearray(d_app_od)
                if d_cm_id != 0:
                    new_cm_id = len(objects) + 1
                    objects.append((6, d_objs[d_cm_id - 1][1]))
                    struct.pack_into("<I", app_buf, len(app_buf) - 20, new_cm_id)
                if d_pm_id != 0:
                    new_pm_id = len(objects) + 1
                    objects.append((8, d_objs[d_pm_id - 1][1]))
                    struct.pack_into("<I", app_buf, len(app_buf) - 12, new_pm_id)
                new_app_id = len(objects) + 1
                objects.append((3, bytes(app_buf)))
            else:
                new_app_id = 0

            new_sub_id = len(objects) + 1
            objects.append((100, _pack_submesh(dst_name, new_ib_id, new_app_id)))
            added_submesh_ids.append(new_sub_id)
            existing_sub_names.add(dst_name)

    total_verts = len(positions)
    if total_verts > 0xFFFF:
        raise ValueError(f"Merged vertex count {total_verts} exceeds IM4M3G uint16 limit")

    # Re-quantize positions & UVs and update the 4 VertexArrays + VertexBuffer + SkinnedMesh
    pb, ps, pos_raw = _quantize_bias_scale_3d(positions)
    ub, us, uv_raw = _quantize_bias_scale_2d(uvs)
    bi_raw = b"".join(struct.pack("<BBBB", *row) for row in bis)
    bw_raw = b"".join(struct.pack("<BBBB", *row) for row in bws)

    objects[pos_va_id - 1] = (20, _encode_va(objects[pos_va_id - 1][1], 2, 3, 0, pos_raw, total_verts))
    objects[uv_va_id - 1] = (20, _encode_va(objects[uv_va_id - 1][1], 2, 2, 0, uv_raw, total_verts))
    objects[sm.bi_va_id - 1] = (20, _encode_va(objects[sm.bi_va_id - 1][1], 1, 4, 0, bi_raw, total_verts))
    objects[sm.bw_va_id - 1] = (20, _encode_va(objects[sm.bw_va_id - 1][1], 1, 4, 0, bw_raw, total_verts))

    vb_buf = bytearray(objects[sm.vb_id - 1][1])
    struct.pack_into("<3ffI", vb_buf, 24, pb[0], pb[1], pb[2], ps, 0)  # norm=0
    struct.pack_into("<3ff", vb_buf, 56, ub[0], ub[1], ub[2], us)
    objects[sm.vb_id - 1] = (21, bytes(vb_buf))

    sm.sub_ids.extend(added_submesh_ids)
    sm.bone_ids = active_bones
    objects[sm.sm_idx] = (16, _pack_skinned_mesh(sm))

    # Strip normals on any remaining VertexBuffers (e.g. shadow quad)
    raw_out = build_im4m3g(objects, compress=False)
    return strip_m3g_vertex_normals(raw_out)
