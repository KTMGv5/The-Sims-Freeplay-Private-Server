"""Tests for DevBridge live telemetry, remote engine manipulation, I/O tap, and JSON response rules."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from sfp_server.app import create_app
from sfp_server.config import ServerSettings


def _make_app_cfg(tmp_path: Path) -> ServerSettings:
    data = tmp_path / "data"
    assets = tmp_path / "assets"
    certs = tmp_path / "certs"
    (assets / "fm-0036").mkdir(parents=True, exist_ok=True)
    return ServerSettings(
        routing_mode="multi_domain",
        public_base_url="http://127.0.0.1:8080",
        data_dir=data,
        assets_dir=assets,
        certs_dir=certs,
        capture_traffic=True,
    )


def test_dev_telemetry_io_dedup_and_command_delivery(tmp_path: Path) -> None:
    app = create_app(_make_app_cfg(tmp_path))
    with TestClient(app) as client:
        st = app.state.storage
        # Regular player gets 403 on Dev telemetry; promoting to dev unlocks telemetry
        acct = st.register_private_account(username="ty", password="secret123", display_name="Ty")
        reg = client.post("/private/login", json={"username": "ty", "password": "secret123"}).json()
        token = reg["account"]["auth_token"]

        snap = {
            "token": token,
            "device_id": "ipad34-ty",
            "username": "ty",
            "platform": "iOS",
            "model": "iPad3,4",
            "os_version": "8.4.1",
            "tweak_version": "1.9.0",
            "fps": 59.4,
            "ram_mb": 212.0,
            "weather_diag": {
                "hooks_ok": True,
                "get_weather_hooked": True,
                "ws_active": True,
                "cur_sym": "0x12345678",
                "applied_rev": 64,
                "desired_rev": 64,
            },
            "engine_vars": [
                {"name": "Core/Renderer/Force Wireframe", "type": "bool", "value": False, "min": 0, "max": 1, "default": 0, "overridden": False},
                {"name": "Game/Cheats/Camera Fit/FOV", "type": "float", "value": 45.0, "min": 10, "max": 120, "default": 45.0, "overridden": False},
            ],
            "engine_actions": ["Game/Take Screenshot", "Game/Cheats/Weather/SnowXmas"],
            "recent_io": [
                {"ts": 1700000100.0, "dir": "OUT", "method": "POST", "status": 0, "bytes": 42, "url": "http://0036-connect.cloudcell.com/CC_Sync.php", "preview": "hex:deadbeef"},
                {"ts": 1700000101.0, "dir": "IN", "method": "HTTP", "status": 200, "bytes": 128, "url": "/private/world", "preview": "{\"ok\":true}"},
            ],
        }
        denied = client.post("/private/dev/telemetry", json=snap)
        assert denied.status_code == 403 and denied.json()["error"] == "dev_role_required"

        st.update_private_account(int(acct["account_id"]), role="dev")
        assert client.post("/private/dev/telemetry", json=snap).status_code == 200
        # Re-posting identical recent_io must deduplicate
        assert client.post("/private/dev/telemetry", json=snap).status_code == 200

        devs = client.get("/admin/dev/devices").json()["devices"]
        assert len(devs) == 1
        assert devs[0]["device_key"] == "ipad34-ty"
        assert devs[0]["weather_diag"]["get_weather_hooked"] is True

        io_data = client.get("/admin/dev/io?limit=50").json()
        assert len(io_data["client_io"]) == 2

        # Invalid command type returns 400
        assert client.post("/admin/dev/command", json={"target": "all", "type": "bogus_cmd"}).status_code == 400

        # Enqueue broadcast + targeted commands
        assert client.post(
            "/admin/dev/command",
            json={"target": "all", "type": "set_var", "payload": {"name": "Core/Renderer/Force Wireframe", "value": 1}},
        ).status_code == 200
        assert client.post(
            "/admin/dev/command",
            json={"target": "ipad24-jeff", "type": "trigger_action", "payload": {"name": "Game/Take Screenshot"}},
        ).status_code == 200

        # ipad34-ty gets the broadcast once via /private/world, NOT ipad24-jeff's targeted cmd
        w1 = client.get("/private/world?device_id=ipad34-ty").json()
        assert len(w1["dev_commands"]) == 1
        assert w1["dev_commands"][0]["type"] == "set_var"

        # Poll again via /private/world -> broadcast already delivered to ipad34-ty
        w2 = client.get("/private/world?device_id=ipad34-ty").json()
        assert w2["dev_commands"] == []

        # Second device receives broadcast + its targeted command via /private/world or telemetry
        w_jeff = client.get("/private/world?device_id=ipad24-jeff").json()
        assert {c["type"] for c in w_jeff["dev_commands"]} == {"set_var", "trigger_action"}

        # Targeted command by username also arrives on /private/heartbeat
        assert client.post(
            "/admin/dev/command",
            json={"target": acct["username"], "type": "refresh_snapshot", "payload": {}},
        ).status_code == 200
        hb = client.post("/private/heartbeat", json={"token": token, "elapsed_sec": 30}).json()
        assert [c["type"] for c in hb["dev_commands"]] == ["refresh_snapshot"]


def test_dev_live_response_rules_and_admin_ui_controls(tmp_path: Path) -> None:
    app = create_app(_make_app_cfg(tmp_path))
    with TestClient(app) as client:
        st = app.state.storage
        st.register_private_account(username="ty", password="secret123", display_name="Ty")
        token = client.post("/private/login", json={"username": "ty", "password": "secret123"}).json()["account"]["auth_token"]

        # Add live override rule on /private/world
        r_resp = client.post(
            "/admin/dev/rules",
            json={
                "path_prefix": "/private/world",
                "json_patch": {"world_weather": {"weather": "stormy"}, "custom_banner": "DevOverride"},
                "note": "Test override",
            },
        )
        assert r_resp.status_code == 200
        rule_id = r_resp.json()["rule"]["id"]

        w = client.get("/private/world").json()
        assert w["world_weather"]["weather"] == "stormy"
        assert w["custom_banner"] == "DevOverride"

        # Rule on /private/me
        r2 = client.post(
            "/admin/dev/rules",
            json={"path_prefix": "/private/me", "json_patch": {"points_per_minute": 999}},
        )
        assert r2.status_code == 200
        me = client.get(f"/private/me?token={token}").json()
        assert me["points_per_minute"] == 999

        # Delete first rule restores original world response without custom_banner
        assert client.delete(f"/admin/dev/rules/{rule_id}").status_code == 200
        w_after = client.get("/private/world").json()
        assert "custom_banner" not in w_after

        # Upgraded Admin HTML serves Dev Lab controls
        html = client.get("/admin").text
        for elem_id in ("tab-dev", "dev-device-sel", "dev-var-search", "dev-action-search", "dev-io-search", "dev-rule-path"):
            assert f'id="{elem_id}"' in html
