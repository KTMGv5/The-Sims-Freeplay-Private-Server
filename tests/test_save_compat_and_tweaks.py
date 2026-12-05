"""Unit and integration tests for Cross-Version Save Compat, Game Tweaks, and Reward Packs."""

from __future__ import annotations

import base64
import hashlib
import re
import struct
import zlib
from pathlib import Path
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from sfp_server.app import create_app
from sfp_server.cdn.game_tweaks import (
    BASE_TWEAK_FILES,
    GAME_TWEAK_PRESETS,
    _unpack_pack_map,
    normalize_tweaks_config,
    patch_actions_sb,
    patch_aging_sb,
    patch_branding_strings_sb,
    patch_buildable_lots_sb,
    patch_careers_sb,
    patch_construction_pricing_sb,
    patch_killswitch_sb,
    patch_motives_sb,
    patch_specials_store_sb,
    patch_tweaks_sb,
    patch_vip_sb,
)
from sfp_server.cdn.homestore_opt import validate_v3_sbin_integrity
from sfp_server.cdn.sbin import parse_sbin_chunks, serialize_sbin
from sfp_server.cloudcell.blob import BinaryReader, BinaryWriter, double_box, double_unbox
from sfp_server.cloudcell.save_compat import (
    ZBIN_MAGIC,
    ZBDS_MAGIC,
    _read_ot1_fields,
    compress_zbin,
    convert_v119_save_to_v5261,
    decompress_cloud_save,
)
from sfp_server.cloudcell.sync import (
    SUBSYNC_GET_DOWNLOAD_URLS,
    SUBSYNC_GET_UPLOAD_URL,
)
from sfp_server.config import ServerSettings
from sfp_server.private.routes import PLAYTIME_REWARD_PACKS

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BASE_SBINS_DIR = _REPO_ROOT / "data" / "base_sbins"


def _make_settings(tmp_path: Path, **overrides) -> ServerSettings:
    return ServerSettings(
        data_dir=tmp_path / "data",
        assets_dir=tmp_path / "assets",
        certs_dir=tmp_path / "certs",
        **overrides,
    )


def _cc_sync(
    client: TestClient,
    *,
    member_id: int,
    game_version: int,
    subsyncs: list[tuple[int, int, int, bytes]],
    client_strings: list[str],
) -> tuple[int, list[bytes]]:
    w = BinaryWriter()
    w.write_u32(31)
    w.write_u32(36)
    w.write_u32(game_version)
    w.write_u32(1)
    for s in client_strings:
        w.write_string(s)
    w.write_u32(0)
    w.write_u32(0)
    w.write_u32(member_id)
    for sid, ver, flag, payload in subsyncs:
        w.write_u32(sid)
        w.write_u32(ver)
        w.write_u32(flag)
        w.write_sub_blob(payload)

    resp = client.post("/CC_Sync.php", content=double_box(w.to_bytes(), xor_seed=0x21))
    assert resp.status_code == 200
    r = BinaryReader(double_unbox(resp.content))
    assert r.read_u32() == 1
    _cfg_ver = r.read_u32()
    out_mid = r.read_u32()
    _b1 = r.read_bool()
    _b2 = r.read_bool()
    blobs = [r.read_sub_blob() for _ in subsyncs]
    assert r.read_u32() == 0
    assert r.eof()
    return out_mid, blobs


def _pack_ot1_table(fields: list[tuple[int, int, bytes]]) -> bytes:
    """Build a valid `ot == 1` SBIN table (`(key_idx, ftype, val_bytes)`)."""
    pos = 4
    tbl = bytearray()
    for k_idx, ft, val_bytes in fields:
        voff = pos + 8
        tbl.extend(struct.pack("<HHHH", k_idx, ft, voff, 0))
        tbl.extend(val_bytes)
        if (len(val_bytes) % 2) != 0:
            tbl.append(0)
        pos = len(tbl) + 4
    return struct.pack("<HH", len(fields), pos) + bytes(tbl)


def _build_minimal_v119_zbds_save(*, version: int = 6000) -> bytes:
    """Construct a minimal valid Android v119 `ZBDS` + gzip `SBIN v4` save."""
    strings = ["version", "player_data", "player_start_version", "version_log"]
    chdr = bytearray()
    cdat = bytearray()
    for s in strings:
        b = s.encode("utf-8") + b"\x00"
        chdr.extend(struct.pack("<II", len(cdat), len(b) - 1))
        cdat.extend(b)

    # DATA layout: 4-byte header + oid0(root) + oid1(player_data) + oid2(version_log array) + oid3(vlog entry)
    data = bytearray(b"\x00\x00\x04\x00")
    ohdr: list[int] = []

    def add_obj(ot: int, body: bytes) -> None:
        while len(data) % 4 != 0:
            data.append(0)
        ohdr.append((len(data) << 3) | ot)
        data.extend(body)

    # oid 0: root
    add_obj(
        1,
        _pack_ot1_table(
            [
                (0, 5, struct.pack("<i", version)),
                (1, 15, struct.pack("<I", 1)),
                (3, 15, struct.pack("<I", 2)),
            ]
        ),
    )
    # oid 1: player_data
    add_obj(1, _pack_ot1_table([(2, 5, struct.pack("<i", version))]))
    # oid 2: version_log pointer array (et = 0x000F, count = 1, entry_oid = 3)
    add_obj(2, struct.pack("<III", 0x000F, 1, 3))
    # oid 3: version_log[0]
    add_obj(1, _pack_ot1_table([(0, 5, struct.pack("<i", version))]))
    while len(data) % 4 != 0:
        data.append(0)

    ohdr_buf = struct.pack(f"<{len(ohdr)}I", *ohdr)
    sbin_v4 = serialize_sbin(
        4,
        [
            (b"STRU", b""),
            (b"FIEL", b""),
            (b"ENUM", b""),
            (b"OHDR", ohdr_buf),
            (b"DATA", bytes(data)),
            (b"CHDR", bytes(chdr)),
            (b"CDAT", bytes(cdat)),
        ],
    )
    comp = zlib.compressobj(6, zlib.DEFLATED, 31)
    gz = comp.compress(sbin_v4) + comp.flush()
    return ZBDS_MAGIC + struct.pack("<I", len(sbin_v4)) + gz


def test_convert_v119_save_to_v5261_downgrades_versions_and_metadata() -> None:
    raw_v119 = _build_minimal_v119_zbds_save(version=6012)
    assert raw_v119.startswith(ZBDS_MAGIC)

    zbin_bytes, meta_b64 = convert_v119_save_to_v5261(
        raw_v119,
        device_name_hint="Pixel 8",
        uploaded_ts_hint=1750000000,
    )
    assert zbin_bytes.startswith(ZBIN_MAGIC)

    # Check decompressed SBIN is v3 with all version fields downgraded to 400
    sbin_v3 = decompress_cloud_save(zbin_bytes)
    ver, chunks = parse_sbin_chunks(sbin_v3)
    assert ver == 3
    ch = {c.tag: c.payload for c in chunks}
    strs = [
        ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
        for o, ln in struct.iter_unpack("<II", ch[b"CHDR"])
    ]
    ohdr = [v for (v,) in struct.iter_unpack("<I", ch[b"OHDR"])]

    root = dict((k, v) for k, _, _, v in _read_ot1_fields(ch[b"DATA"], ohdr, strs, 0))
    assert root["version"] == 400
    pd = dict((k, v) for k, _, _, v in _read_ot1_fields(ch[b"DATA"], ohdr, strs, 1))
    assert pd["player_start_version"] == 400
    vl = dict((k, v) for k, _, _, v in _read_ot1_fields(ch[b"DATA"], ohdr, strs, 3))
    assert vl["version"] == 400

    # Check x-amz-meta-db decodes to SBIN v3 containing content-md5 & version=400 & platform=0
    meta_sbin = base64.b64decode(meta_b64)
    m_ver, m_chunks = parse_sbin_chunks(meta_sbin)
    assert m_ver == 3
    m_ch = {c.tag: c.payload for c in m_chunks}
    m_strs = [
        m_ch[b"CDAT"][o : o + ln].decode("utf-8", errors="replace")
        for o, ln in struct.iter_unpack("<II", m_ch[b"CHDR"])
    ]
    m_ohdr = [v for (v,) in struct.iter_unpack("<I", m_ch[b"OHDR"])]
    m_fields = dict((k, v) for k, _, _, v in _read_ot1_fields(m_ch[b"DATA"], m_ohdr, m_strs, 0))
    assert m_fields["version"] == 400
    assert m_fields["platform"] == 0
    assert m_fields["uploaded"] == 1750000000
    assert "Pixel 8" in m_strs


def test_cross_version_party_boat_download_isolation_and_fallback(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, routing_mode="multi_domain")
    ios_dev = ["com.ea.sims3deluxe.ipad.inc", "AA", "ID-IOS-1", "iOS", "iPad3,4", "8.4.1", ""]
    android_dev = ["com.ea.games.simsfreeplay_row", "BB", "ID-AND-1", "Android", "Pixel", "14", ""]
    ios_neighbor = ["com.ea.sims3deluxe.ipad.inc", "CC", "ID-IOS-2", "iOS", "iPad3,4", "8.4.1", ""]

    with TestClient(create_app(cfg)) as client:
        mid_ios, _ = _cc_sync(client, member_id=0xFFFFFFFF, game_version=1665, subsyncs=[], client_strings=ios_dev)
        mid_and, _ = _cc_sync(client, member_id=0xFFFFFFFF, game_version=6000, subsyncs=[], client_strings=android_dev)
        mid_ios_nbr, _ = _cc_sync(client, member_id=0xFFFFFFFF, game_version=1665, subsyncs=[], client_strings=ios_neighbor)

        # Android player uploads a ZBDS v119 save
        v119_save = _build_minimal_v119_zbds_save(version=6000)
        up_req = BinaryWriter()
        up_req.write_string(base64.b64encode(hashlib.md5(v119_save).digest()).decode("ascii"))
        up_req.write_string("")
        _, [up_blob] = _cc_sync(
            client,
            member_id=mid_and,
            game_version=6000,
            subsyncs=[(SUBSYNC_GET_UPLOAD_URL, 1, 0, up_req.to_bytes())],
            client_strings=android_dev,
        )
        up_url = BinaryReader(up_blob).read_string()
        assert up_url.endswith(f"/cloudsave/upload/{mid_and}/v119")
        assert client.put(urlparse(up_url).path, content=v119_save).status_code == 200

        # iOS neighbor uploads a native ZBIN v5.26.1 save
        ios_save = compress_zbin(decompress_cloud_save(_build_minimal_v119_zbds_save(version=400)))
        r_ios_put = client.put(f"/cloudsave/upload/{mid_ios_nbr}/ios", content=ios_save)
        assert r_ios_put.status_code == 200

        # 1. Own save remains strictly isolated: Android requesting own save for member with only ios save
        #    stays on `/v119` (not falling back to `ios`) -> HEAD/GET returns 404.
        own_and_req = BinaryWriter()
        own_and_req.write_u32(0)
        _, [own_and_view_blob] = _cc_sync(
            client,
            member_id=mid_ios_nbr,  # target == sender -> own save isolation
            game_version=6000,
            subsyncs=[(SUBSYNC_GET_DOWNLOAD_URLS, 1, 0, own_and_req.to_bytes())],
            client_strings=android_dev,
        )
        r_own = BinaryReader(own_and_view_blob)
        assert r_own.read_u32() == 4
        own_pairs = [(r_own.read_string(), r_own.read_string()) for _ in range(4)]
        assert own_pairs[2][0] == f"http://cdn.skum.eamobile.com/cloudsave/download/{mid_ios_nbr}/v119"
        assert client.head(urlparse(own_pairs[2][0]).path).status_code == 404

        #    And iOS requesting own save for member with only v119 save stays on `/ios` (404).
        own_ios_req = BinaryWriter()
        own_ios_req.write_u32(0)
        _, [own_ios_view_blob] = _cc_sync(
            client,
            member_id=mid_and,  # target == sender -> own save isolation
            game_version=1665,
            subsyncs=[(SUBSYNC_GET_DOWNLOAD_URLS, 1, 0, own_ios_req.to_bytes())],
            client_strings=ios_dev,
        )
        r_own_ios = BinaryReader(own_ios_view_blob)
        assert r_own_ios.read_u32() == 4
        own_ios_pairs = [(r_own_ios.read_string(), r_own_ios.read_string()) for _ in range(4)]
        assert own_ios_pairs[2][0] == f"http://cdn.skum.eamobile.com/cloudsave/download/{mid_and}/ios"
        assert client.head(urlparse(own_ios_pairs[2][0]).path).status_code == 404

        # 2. Party Boat visit: iOS player visits Android player -> serves converted `ios_compat`!
        visit_and_req = BinaryWriter()
        visit_and_req.write_u32(1)
        visit_and_req.write_u32(mid_and)
        _, [visit_blob] = _cc_sync(
            client,
            member_id=mid_ios,
            game_version=1665,
            subsyncs=[(SUBSYNC_GET_DOWNLOAD_URLS, 1, 0, visit_and_req.to_bytes())],
            client_strings=ios_dev,
        )
        vr = BinaryReader(visit_blob)
        assert vr.read_u32() == 4
        vpairs = [(vr.read_string(), vr.read_string()) for _ in range(4)]
        assert vpairs[2][0] == f"http://cdn.skum.eamobile.com/cloudsave/download/{mid_and}/ios_compat"
        dl_path = urlparse(vpairs[2][1]).path

        h_resp = client.head(dl_path)
        assert h_resp.status_code == 200
        assert "x-amz-meta-db" in h_resp.headers

        g_resp = client.get(dl_path)
        assert g_resp.status_code == 200
        assert g_resp.content.startswith(ZBIN_MAGIC)

        # 3. Party Boat visit: Android player visits iOS neighbor -> falls back to `/ios`
        visit_ios_req = BinaryWriter()
        visit_ios_req.write_u32(1)
        visit_ios_req.write_u32(mid_ios_nbr)
        _, [visit_ios_blob] = _cc_sync(
            client,
            member_id=mid_and,
            game_version=6000,
            subsyncs=[(SUBSYNC_GET_DOWNLOAD_URLS, 1, 0, visit_ios_req.to_bytes())],
            client_strings=android_dev,
        )
        vr2 = BinaryReader(visit_ios_blob)
        assert vr2.read_u32() == 4
        vpairs2 = [(vr2.read_string(), vr2.read_string()) for _ in range(4)]
        assert vpairs2[2][0] == f"http://cdn.skum.eamobile.com/cloudsave/download/{mid_ios_nbr}/ios"


def test_normalize_tweaks_and_reward_packs_and_admin_api(tmp_path: Path) -> None:
    clamped = normalize_tweaks_config(
        {
            "preset": "custom",
            "baby_time_sec": 1,
            "egg_time_sec": 9999999,
            "action_time_scale": 0.001,
            "build_time_scale": 0.001,
            "motive_decay_scale": -5.0,
            "career_income_mult": 99.0,
            "xp_multiplier": 50.0,
            "refund_percent": 500,
            "vip_points_scale": 0.0001,
            "camera_unlock": False,
            "free_age_control": False,
        }
    )
    assert clamped["baby_time_sec"] == 30
    assert clamped["egg_time_sec"] == 86400
    assert clamped["action_time_scale"] == 0.05
    assert clamped["build_time_scale"] == 0.02
    assert clamped["motive_decay_scale"] == 0.0
    assert clamped["career_income_mult"] == 5.0
    assert clamped["xp_multiplier"] == 10.0
    assert clamped["refund_percent"] == 100
    assert clamped["vip_points_scale"] == 0.01
    assert clamped["camera_unlock"] is False
    assert clamped["free_age_control"] is False

    for p_name in ("classic", "fast_fun", "sandbox", "hardcore"):
        assert p_name in GAME_TWEAK_PRESETS

    # Expanded Playtime Store reward packs
    for key in (
        "simoleons_250k",
        "lp_100",
        "sp_100",
        "mega_pack",
        "simoleons_1m",
        "lp_500",
        "sp_500",
        "builder_vault",
    ):
        assert key in PLAYTIME_REWARD_PACKS

    # Admin /admin/game-tweaks GET & POST error when base_sbins missing + ES5 check on /admin
    cfg = _make_settings(tmp_path, routing_mode="multi_domain")
    with TestClient(create_app(cfg)) as client:
        r_get = client.get("/admin/game-tweaks")
        assert r_get.status_code == 200
        j = r_get.json()
        assert j["base_sbins_ready"] is False
        for p_name in ("classic", "fast_fun", "sandbox", "hardcore"):
            assert p_name in j["presets"]
        assert j["config"]["preset"] == "fast_fun"

        r_post = client.post("/admin/game-tweaks", json={"preset": "sandbox"})
        assert r_post.status_code == 400
        assert "base_sbins" in r_post.json()["detail"]

        ui_html = client.get("/admin").text
        assert "Private Edition" in ui_html
        scripts = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", ui_html, flags=re.DOTALL))
        assert not re.search(r"\b(let|const)\s+", scripts)
        assert "=>" not in scripts
        assert "`" not in scripts


@pytest.mark.skipif(
    not all((_BASE_SBINS_DIR / fn).is_file() for fn in BASE_TWEAK_FILES),
    reason="Stock v5.26.1 base_sbins not exported in this environment",
)
def test_real_v5261_sbin_patchers_preserve_v3_integrity() -> None:
    cfg = GAME_TWEAK_PRESETS["sandbox"]

    patched_tw, ch_tw = patch_tweaks_sb((_BASE_SBINS_DIR / "tweaks.sb").read_bytes(), cfg)
    validate_v3_sbin_integrity("/published/data/tweaks.sb", patched_tw)
    assert ch_tw["BABY_BUILDING_TIME"] == 60
    assert ch_tw["XP_DEFAULT_FACTOR"] == 4.0
    assert ch_tw["CLICK_TELEMETRY_TRACKING_PROBABILITY"] == 0.0
    assert ch_tw["VIP_PROFESSION_DOUBLE_RESOURCE_DROPS_ALWAYS"] == 1

    patched_pr, ch_pr = patch_construction_pricing_sb(
        (_BASE_SBINS_DIR / "construction_pricing.sb").read_bytes(), refund_pct=100
    )
    validate_v3_sbin_integrity("/published/data/construction_pricing.sb", patched_pr)
    assert ch_pr["room_refund_percent"] == 100
    assert ch_pr["pool_refund_percent"] == 100
    assert ch_pr["patio_refund_percent"] == 100
    assert ch_pr["basement_refund_percent"] == 100

    patched_vip, ch_vip = patch_vip_sb((_BASE_SBINS_DIR / "vip.sb").read_bytes(), points_scale=0.15)
    validate_v3_sbin_integrity("/published/data/vip.sb", patched_vip)
    assert len(ch_vip["vip_levels"]) == 15

    patched_ks, ch_ks = patch_killswitch_sb((_BASE_SBINS_DIR / "killswitch.sb").read_bytes(), debloat_ads=True, zero_lp_qc=True)
    validate_v3_sbin_integrity("/published/data/killswitch.sb", patched_ks)
    assert ch_ks["disabled_features"] >= 15
    assert ch_ks["zero_lp_quick_complete"] == 1

    patched_act, ch_act = patch_actions_sb((_BASE_SBINS_DIR / "actions.sb").read_bytes(), time_scale=0.35)
    validate_v3_sbin_integrity("/published/data/actions.sb", patched_act)
    assert ch_act["phases_scaled"] > 500

    patched_bl, ch_bl = patch_buildable_lots_sb((_BASE_SBINS_DIR / "buildable_lots.sb").read_bytes(), time_scale=0.15, free_sim_move=True)
    validate_v3_sbin_integrity("/published/data/buildable_lots.sb", patched_bl)
    assert ch_bl["timers_scaled"] > 100
    assert ch_bl["move_costs_zeroed"] == 2

    patched_mt, ch_mt = patch_motives_sb((_BASE_SBINS_DIR / "motives.sb").read_bytes(), decay_scale=0.0)
    validate_v3_sbin_integrity("/published/data/motives.sb", patched_mt)
    assert ch_mt["rates_scaled"] > 50

    patched_ag, ch_ag = patch_aging_sb((_BASE_SBINS_DIR / "aging.sb").read_bytes(), free_age_control=True)
    validate_v3_sbin_integrity("/published/data/aging.sb", patched_ag)
    assert ch_ag["rows_zeroed"] > 10

    patched_car, ch_car = patch_careers_sb((_BASE_SBINS_DIR / "careers.sb").read_bytes(), income_mult=2.0)
    validate_v3_sbin_integrity("/published/data/careers.sb", patched_car)
    assert ch_car["levels_scaled"] > 50

    events_list = _REPO_ROOT / "assets" / "fm-0036" / "datapush_dlc_events.txt"
    if events_list.is_file():
        emap = _unpack_pack_map(events_list, events_list.parent)
        eng = emap.get("/published/strings/ENG_US/sims3_deluxe_ios.sb")
        if eng:
            patched_str, cnt_str = patch_branding_strings_sb(eng, custom_branding=True)
            validate_v3_sbin_integrity("/published/strings/ENG_US/sims3_deluxe_ios.sb", patched_str)
            assert cnt_str == 15

    for fn in ("dynamic_sales.sb", "sales_modifications.sb", "timed_events_mtx.sb"):
        patched_sp, count = patch_specials_store_sb((_BASE_SBINS_DIR / fn).read_bytes(), filename=fn)
        validate_v3_sbin_integrity(f"/published/data/{fn}", patched_sp)
        assert count >= 0


def test_world_weather_admin_and_private_endpoints(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, routing_mode="multi_domain")
    with TestClient(create_app(cfg)) as client:
        # 1. Default weather is disabled / revision 0
        r0 = client.get("/admin/weather")
        assert r0.status_code == 200
        assert r0.json()["enabled"] is False
        assert r0.json()["revision"] == 0

        # 2. Invalid weather value rejected with 400
        r_bad = client.post("/admin/weather", json={"enabled": True, "weather": "tornado"})
        assert r_bad.status_code == 400

        # 3. Enable snow + night from admin -> bumps revision & reflects in /private/world, /private/me, /private/heartbeat
        r_set = client.post(
            "/admin/weather",
            json={"enabled": True, "weather": "snow", "time_of_day": "night"},
        )
        assert r_set.status_code == 200
        j_set = r_set.json()
        assert j_set["ok"] is True
        assert j_set["enabled"] is True
        assert j_set["weather"] == "snow"
        assert j_set["time_of_day"] == "night"
        assert j_set["revision"] == 1

        r_world = client.get("/private/world")
        assert r_world.status_code == 200
        assert r_world.json()["world_weather"]["weather"] == "snow"
        assert r_world.json()["world_weather"]["revision"] == 1

        # Register account and check /private/me and /private/heartbeat include world_weather
        reg = client.post(
            "/private/register",
            json={"username": "weatheruser", "password": "secret123"},
        ).json()
        tok = reg["account"]["auth_token"]

        me = client.get(f"/private/me?token={tok}").json()
        assert me["world_weather"]["weather"] == "snow"
        assert me["world_weather"]["time_of_day"] == "night"

        hb = client.post("/private/heartbeat", json={"token": tok, "elapsed_sec": 60}).json()
        assert hb["world_weather"]["revision"] == 1

        # Turn off server weather
        r_off = client.post("/admin/weather", json={"enabled": False})
        assert r_off.status_code == 200
        assert r_off.json()["enabled"] is False
        assert r_off.json()["revision"] == 2


def test_inject_load_dylib_and_patch_macho32() -> None:
    from tools.build_modded_ipa import (
        DEFAULT_EMBED_NAME,
        LC_CODE_SIGNATURE,
        LC_LOAD_DYLIB,
        LC_SEGMENT,
        MH_MAGIC,
        _parse_macho32,
        inject_load_dylib_and_patch_macho32,
    )

    # Construct a minimal valid 32-bit Mach-O with __TEXT segment (with 1 section at offset 1024),
    # __LINKEDIT segment, and trailing LC_CODE_SIGNATURE (at offset 960..1024 -> wait sig past section)
    hdr_space = 1024
    sec_off = 1024
    # Segment 1: __TEXT (56 + 68 = 124 bytes) with section offset = 1024
    seg_text = struct.pack(
        "<2I16s8I",
        LC_SEGMENT,
        124,
        b"__TEXT\x00".ljust(16, b"\x00"),
        0x4000,
        0x1000,
        0,
        sec_off + 256,
        7,
        5,
        1,
        0,
    ) + struct.pack(
        "<16s16s9I",
        b"__text\x00".ljust(16, b"\x00"),
        b"__TEXT\x00".ljust(16, b"\x00"),
        0x4400,
        256,
        sec_off,
        2,
        0,
        0,
        0,
        0,
        0,
    )
    sig_dataoff = sec_off + 256
    # Segment 2: __LINKEDIT (56 bytes)
    seg_le = struct.pack(
        "<2I16s8I",
        LC_SEGMENT,
        56,
        b"__LINKEDIT\x00".ljust(16, b"\x00"),
        0x5000,
        0x1000,
        sig_dataoff,
        64,
        1,
        1,
        0,
        0,
    )
    # LC_CODE_SIGNATURE (16 bytes)
    lc_sig = struct.pack("<4I", LC_CODE_SIGNATURE, 16, sig_dataoff, 64)
    cmds_blob = seg_text + seg_le + lc_sig
    mach_hdr = struct.pack("<7I", MH_MAGIC, 12, 9, 2, 3, len(cmds_blob), 0)
    raw = bytearray(hdr_space + 256 + 64)
    raw[:28] = mach_hdr
    raw[28 : 28 + len(cmds_blob)] = cmds_blob

    patched, meta = inject_load_dylib_and_patch_macho32(
        bytes(raw), DEFAULT_EMBED_NAME, patch_thumb_constants=False
    )
    assert meta["sig_stripped"] is True
    assert len(patched) == sig_dataoff
    parsed = _parse_macho32(bytearray(patched))
    assert parsed["code_sig"] is None
    assert parsed["min_sec_off"] == sec_off
    dylib_cmds = [(off, sz) for off, cmd, sz in parsed["cmds"] if cmd == LC_LOAD_DYLIB]
    assert len(dylib_cmds) == 1
    dl_off, _ = dylib_cmds[0]
    cur_ver, compat_ver = struct.unpack_from("<2I", patched, dl_off + 16)
    assert cur_ver == 0x00010702
    assert compat_ver == 0x00000000


def test_ios_tweak_native_perf_graph_and_gl_swap_hook() -> None:
    tweak_src = (
        Path(__file__).resolve().parent.parent / "tweak" / "SFPPrivate.m"
    ).read_text(encoding="utf-8")
    assert '#define SFP_TWEAK_VERSION "1.7.2"' in tweak_src
    assert "@interface SFPPerfGraphView : UIView" in tweak_src
    assert 'sel_registerName("presentRenderbuffer:")' in tweak_src
    assert "SFPResidentMemoryMB" in tweak_src
    assert "syncPerfGraphState" in tweak_src


def test_android_smali_no_private_static_helpers_for_inner_classes() -> None:
    smali_path = (
        Path(__file__).resolve().parent.parent
        / "android-tweak"
        / "smali"
        / "com"
        / "sfp"
        / "privateclient"
        / "SFPPrivateClient.smali"
    )
    text = smali_path.read_text(encoding="utf-8")
    assert ".method private static " not in text


def test_admin_status_and_ui_dashboard_updates(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, routing_mode="multi_domain")
    with TestClient(create_app(cfg)) as client:
        st = client.get("/admin/status")
        assert st.status_code == 200
        body = st.json()
        for key in (
            "world_weather",
            "modded_ipa_mb",
            "tweak_deb_kb",
            "android_apk_mb",
            "manifest_data_push_id",
            "base_sbins_ready",
        ):
            assert key in body

        ui_resp = client.get("/admin")
        assert ui_resp.status_code == 200
        html = ui_resp.text
        assert 'href="/setup"' not in html
        assert "stat-weather" in html
        assert "dist-ipa-badge" in html
        assert "Party Boat Cross-Play OK" in html

        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.DOTALL)
        assert scripts
        js = "\n".join(scripts)
        assert not re.search(r"\b(?:const|let)\s+[A-Za-z_$]", js)
        assert "=>" not in js
        assert "`" not in js
