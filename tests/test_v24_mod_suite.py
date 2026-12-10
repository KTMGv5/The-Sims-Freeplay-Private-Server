"""v2.4.0 tests: iOS Mod Suite (FreeCam, Atmosphere, BuildQoL, SoundPack), Engine Bridge API v4 & SoundPack endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from sfp_server.app import create_app
from sfp_server.config import ServerSettings


def test_v24_mod_suite_registry_and_soundpacks(tmp_path: Path) -> None:
    cfg = ServerSettings(
        data_dir=tmp_path / "data",
        assets_dir=tmp_path / "assets",
        certs_dir=tmp_path / "certs",
        routing_mode="multi_domain",
    )
    cfg.ensure_dirs()
    (cfg.tweak_dir / "sfp-private-addons.deb").write_bytes(b"!<arch>\naddons")
    for fn in (
        "sfp-plugin-quicktown.deb",
        "sfp-plugin-freecam.deb",
        "sfp-plugin-atmosphere.deb",
        "sfp-plugin-buildqol.deb",
        "sfp-plugin-soundpack.deb",
    ):
        (cfg.plugins_dir / fn).write_bytes(b"!<arch>\ndeb-" + fn.encode("ascii"))

    music_dir = cfg.plugins_dir / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    (music_dir / "LoFi_Town.mp3").write_bytes(b"ID3dummy-mp3-data")

    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. All 6 curated plugins registered & enabled
        plugs = client.get("/admin/plugins").json()["plugins"]
        by_id = {p["plugin_id"]: p for p in plugs}
        expected_ids = {
            "com.sfp.plugin.addons",
            "com.sfp.plugin.quicktown",
            "com.sfp.plugin.freecam",
            "com.sfp.plugin.atmosphere",
            "com.sfp.plugin.buildqol",
            "com.sfp.plugin.soundpack",
        }
        assert expected_ids <= set(by_id.keys())
        for pid in expected_ids:
            assert by_id[pid]["enabled"] is True

        # 2. /private/plugins + /tweak/plugins/*.deb + /tweak setup page expose them all
        p_resp = client.get("/private/plugins?platform=ios").json()
        assert p_resp["ok"] is True
        assert expected_ids <= {p["plugin_id"] for p in p_resp["plugins"]}

        for fn in (
            "sfp-plugin-freecam.deb",
            "sfp-plugin-atmosphere.deb",
            "sfp-plugin-buildqol.deb",
            "sfp-plugin-soundpack.deb",
        ):
            r = client.get(f"/tweak/plugins/{fn}")
            assert r.status_code == 200 and r.content.startswith(b"!<arch>")

        tweak_html = client.get("/tweak").text
        assert "FreeCam &amp; Street-Level Camera" in tweak_html
        assert "Atmosphere &amp; Shader Styler" in tweak_html
        assert "Build Mode &amp; Town QoL" in tweak_html
        assert "Custom Jukebox &amp; Theme Pack" in tweak_html

        # 3. SoundPack API & audio serving + traversal block
        sp = client.get("/private/soundpacks").json()
        assert sp["ok"] is True
        assert len(sp["tracks"]) == 1
        assert sp["tracks"][0]["filename"] == "LoFi_Town.mp3"
        dl = client.get("/tweak/plugins/music/LoFi_Town.mp3")
        assert dl.status_code == 200 and dl.content == b"ID3dummy-mp3-data"
        assert client.get("/tweak/plugins/music/..%2Fsfp-plugin-freecam.deb").status_code == 404
        assert client.get("/tweak/plugins/music/evil.sh").status_code == 404


def test_v24_ios_plugin_sources_and_isolation() -> None:
    tweak_dir = Path(__file__).resolve().parent.parent / "tweak"
    api_src = (tweak_dir / "SFPAddonAPI.h").read_text(encoding="utf-8")
    core_src = (tweak_dir / "SFPPrivateCore.m").read_text(encoding="utf-8")
    addons_src = (tweak_dir / "SFPPrivateAddons.m").read_text(encoding="utf-8")
    build_sh = (tweak_dir / "build.sh").read_text(encoding="utf-8")

    assert "registerEngineBridgeWithSetter:" in api_src
    assert "registerEngineBridgeWithSetter:" in core_src
    assert "registerEngineBridgeWithSetter:" in addons_src
    assert "SFPModCatalogViewController" in core_src

    plugins_dir = tweak_dir / "plugins"
    for fname, must_contain in (
        ("SFPFreeCamPlugin.m", ("Camera/Pitch min", "Camera/Near/FOV Y", "Camera/iPad/Max zoom")),
        ("SFPAtmospherePlugin.m", ("Ultra Sharp HD", "Golden Hour", "Midnight Neon", "Core/Renderer/Reload Shaders")),
        ("SFPBuildQoLPlugin.m", ("Game/UI/Lucky Spin/Auto Spin", "Game/Badging/Build Mode/Clear New Items", "Game/CAS/Ownership override", "isDevUser")),
        ("SFPSoundPackPlugin.m", ("AVAudioPlayer", "AVAudioSessionCategoryAmbient", "/Library/Application Support/SFPPlugins/Music")),
    ):
        src = (plugins_dir / fname).read_text(encoding="utf-8")
        for token in must_contain:
            assert token in src, f"{token} missing in {fname}"
        assert fname.replace(".m", "") in build_sh
