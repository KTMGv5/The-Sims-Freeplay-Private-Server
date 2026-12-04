"""Tests for adaptive Classic/Modern UI detection, ES5 script compatibility, and Android VPN support."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from sfp_server.app import create_app
from sfp_server.config import PROJECT_ROOT, ServerSettings
from sfp_server.tls.ca import CertificateAuthority
from sfp_server.ui_compat import UI_HEAD_BOOTSTRAP_SCRIPT, detect_client_profile

_UA_IOS6 = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 6_1_6 like Mac OS X) "
    "AppleWebKit/536.26 (KHTML, like Gecko) Version/6.0 Mobile/10B500 Safari/8536.25"
)
_UA_IOS8 = (
    "Mozilla/5.0 (iPad; CPU OS 8_4_1 like Mac OS X) "
    "AppleWebKit/600.1.4 (KHTML, like Gecko) Version/8.0 Mobile/12H321 Safari/600.1.4"
)
_UA_IOS17 = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
)
_UA_ANDROID5 = (
    "Mozilla/5.0 (Linux; Android 5.1.1; Nexus 7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/49.0.2623.91 Safari/537.36"
)
_UA_ANDROID14 = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)
_UA_DESKTOP = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


def _make_cfg(tmp_path: Path) -> ServerSettings:
    return ServerSettings(
        data_dir=tmp_path / "data",
        assets_dir=tmp_path / "assets",
        certs_dir=tmp_path / "certs",
    )


def test_detect_client_profile_legacy_and_modern() -> None:
    p6 = detect_client_profile(_UA_IOS6)
    assert p6["platform"] == "ios"
    assert p6["legacy"] is True
    assert p6["html_class"] == "ui-classic plat-ios"

    p8 = detect_client_profile(_UA_IOS8)
    assert p8["platform"] == "ios" and p8["mode"] == "classic"

    p_and5 = detect_client_profile(_UA_ANDROID5)
    assert p_and5["platform"] == "android" and p_and5["mode"] == "classic"

    p_and14 = detect_client_profile(_UA_ANDROID14)
    assert p_and14["platform"] == "android" and p_and14["mode"] == "modern"

    p_ios17 = detect_client_profile(_UA_IOS17)
    assert p_ios17["platform"] == "ios" and p_ios17["mode"] == "modern"

    p_desk = detect_client_profile(_UA_DESKTOP)
    assert p_desk["platform"] == "desktop" and p_desk["mode"] == "modern"

    # Explicit overrides take precedence
    assert detect_client_profile(_UA_DESKTOP, "classic")["mode"] == "classic"
    assert detect_client_profile(_UA_IOS6, "modern")["mode"] == "modern"


def test_ui_pages_serve_es5_and_adaptive_classes(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    with TestClient(create_app(cfg)) as client:
        for route in ("/admin", "/vpn", "/tweak"):
            r_old = client.get(route, headers={"User-Agent": _UA_IOS6})
            assert r_old.status_code == 200
            assert 'class="ui-classic plat-ios"' in r_old.text

            r_and = client.get(route, headers={"User-Agent": _UA_ANDROID14})
            assert r_and.status_code == 200
            assert 'class="ui-modern plat-android"' in r_and.text

            r_ov = client.get(route + "?ui=classic", headers={"User-Agent": _UA_ANDROID14})
            assert r_ov.status_code == 200
            assert 'class="ui-classic plat-android"' in r_ov.text


def test_ui_scripts_are_strict_es5() -> None:
    admin_html = (PROJECT_ROOT / "sfp_server" / "admin" / "ui.html").read_text(encoding="utf-8")
    vpn_html = (PROJECT_ROOT / "sfp_server" / "vpn" / "portal.html").read_text(encoding="utf-8")
    sources = [
        ("admin/ui.html", "\n".join(re.findall(r"<script>([\s\S]*?)</script>", admin_html))),
        ("vpn/portal.html", "\n".join(re.findall(r"<script>([\s\S]*?)</script>", vpn_html))),
        ("UI_HEAD_BOOTSTRAP_SCRIPT", UI_HEAD_BOOTSTRAP_SCRIPT),
    ]
    forbidden = [
        (r"\basync\s+function\b", "async function"),
        (r"\bawait\b", "await"),
        (r"=>", "arrow function"),
        (r"\?\?", "nullish coalescing"),
        (r"\bconst\s+", "const declaration"),
        (r"\blet\s+", "let declaration"),
        (r"\bfetch\s*\(", "fetch() call"),
        (r"`", "template literal backtick"),
    ]
    for label, js in sources:
        assert js.strip(), f"Empty script in {label}"
        for pattern, desc in forbidden:
            m = re.search(pattern, js)
            assert m is None, f"{label} contains forbidden ES6+ syntax ({desc}): {m.group(0)!r}"


def test_android_vpn_sswan_guide_and_apk_routes(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    with TestClient(create_app(cfg)) as client:
        # Configure VPN host + test user
        upd = client.post(
            "/vpn/api/config",
            json={
                "public_host": "vpn.example.org",
                "lan_ip": "192.168.1.50",
                "dns_primary": "192.168.1.50",
                "psk": "AndroidTestPSK2026",
            },
        )
        assert upd.status_code == 200
        client.post(
            "/vpn/api/users",
            json={"username": "pixel8", "password": "PixelPass99", "label": "Pixel 8"},
        )

        # Public .sswan profile
        ss_pub = client.get("/vpn/android.sswan?user=pixel8")
        assert ss_pub.status_code == 200
        assert "application/vnd.strongswan.profile" in ss_pub.headers["content-type"]
        prof = json.loads(ss_pub.content.decode("utf-8"))
        assert prof["type"] == "ikev2-eap"
        assert prof["remote"]["addr"] == "vpn.example.org"
        assert prof["remote"]["id"] == "vpn.example.org"
        assert prof["local"]["eap_id"] == "pixel8"

        ca = CertificateAuthority(cfg.certs_dir)
        ca.ensure_ca()
        assert base64.b64decode(prof["remote"]["cert"]) == ca.ca_cert_der()

        # LAN .sswan profile
        ss_lan = client.get("/vpn/android.sswan?user=pixel8&use_lan=true")
        assert ss_lan.status_code == 200
        prof_lan = json.loads(ss_lan.content.decode("utf-8"))
        assert prof_lan["remote"]["addr"] == "192.168.1.50"

        # Android copy-paste text guide
        guide = client.get("/vpn/android-guide.txt?user=pixel8")
        assert guide.status_code == 200
        assert "IKEv2/IPSec PSK" in guide.text
        assert "L2TP/IPSec PSK" in guide.text
        assert "AndroidTestPSK2026" in guide.text
        assert "pixel8" in guide.text
        assert "PixelPass99" in guide.text

        # APK download 404 when absent -> 200 when placed + status reflects it + crash count
        assert client.get("/tweak/sfp-v119-private.apk").status_code == 404
        st_before = client.get("/admin/status").json()
        assert st_before["android_apk_ready"] is False
        assert st_before["crash_reports_count"] == 0

        apk_dir = cfg.data_dir / "android"
        apk_dir.mkdir(parents=True, exist_ok=True)
        (apk_dir / "sfp-v119-private.apk").write_bytes(b"PK\x03\x04dummy-apk")

        client.post("/private/crash-report", json={"device_model": "iPad3,4", "report": "SIGSEGV test"})

        apk_resp = client.get("/tweak/sfp-v119-private.apk")
        assert apk_resp.status_code == 200
        assert "application/vnd.android.package-archive" in apk_resp.headers["content-type"]

        st_after = client.get("/admin/status").json()
        assert st_after["android_apk_ready"] is True
        assert st_after["crash_reports_count"] == 1
