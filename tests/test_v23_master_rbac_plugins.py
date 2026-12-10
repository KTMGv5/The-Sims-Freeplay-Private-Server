"""v2.3.0 tests: Stealth Admin Master Auth, RBAC roles, Rolling Backups, iOS Plugin Registry & PG16 parity."""

from __future__ import annotations

from pathlib import Path
import secrets
from urllib.parse import quote_plus
import zipfile

from fastapi.testclient import TestClient
import pytest

from sfp_server.app import create_app
from sfp_server.config import ServerSettings
from sfp_server.storage import ServerStorage, hash_password_b64, verify_password_b64


def _make_locked_settings(tmp_path: Path) -> ServerSettings:
    data = tmp_path / "data"
    assets = tmp_path / "assets"
    certs = tmp_path / "certs"
    (assets / "fm-0036").mkdir(parents=True, exist_ok=True)
    return ServerSettings(
        data_dir=data,
        assets_dir=assets,
        certs_dir=certs,
        routing_mode="multi_domain",
        admin_auth_enabled=True,
        admin_portal_path="/_sfp_master",
        rolling_backup_interval_hours=6.0,
        rolling_backup_keep=3,
    )


def test_stealth_admin_lock_pbkdf2_rate_limit_portal_move_and_logout(tmp_path: Path) -> None:
    cfg = _make_locked_settings(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        st: ServerStorage = app.state.storage
        h = hash_password_b64("SuperSecretPass!23")
        parts = h.split("$")
        assert parts[0] == "pbkdf2_sha256" and parts[1] == "260000" and len(parts) == 4
        assert verify_password_b64("SuperSecretPass!23", h) is True
        assert verify_password_b64("wrong", h) is False

        st.ensure_admin_user("admin", "SuperSecretPass!23", role="admin")

        # 1. Unauthenticated /admin and /admin/* return strict 404 Not Found
        for p in ("/admin", "/admin/", "/admin/status", "/admin/accounts", "/admin/plugins"):
            r = client.get(p)
            assert r.status_code == 404
            assert r.text == "Not Found"

        # 2. Public endpoints hide /admin links when admin_auth_enabled=True
        root_json = client.get("/").json()
        assert "admin_ui" not in root_json
        assert "admin_status" not in root_json
        tweak_html = client.get("/tweak").text
        assert 'href="/admin"' not in tweak_html

        # 3. Stealth login portal serves login form
        gate = client.get("/_sfp_master")
        assert gate.status_code == 200
        assert "Admin Master Gate" in gate.text

        # 4. Brute-force rate limiter locks out after 5 failures -> 429
        for _ in range(5):
            bad = client.post("/_sfp_master/login", json={"username": "admin", "password": "wrong"})
            assert bad.status_code == 401
        locked = client.post("/_sfp_master/login", json={"username": "admin", "password": "SuperSecretPass!23"})
        assert locked.status_code == 429
        assert "Retry-After" in locked.headers

        # Clear limiter for clean login verification
        app.state.admin_rate_limiter.clear("testclient")

        # 5. Valid login issues cookie + token and unlocks /admin/*
        ok_login = client.post(
            "/_sfp_master/login",
            json={"username": "admin", "password": "SuperSecretPass!23"},
        )
        assert ok_login.status_code == 200
        login_data = ok_login.json()
        assert login_data["ok"] is True
        adm_token = login_data["token"]
        assert "sfp_admin_session=" in ok_login.headers.get("set-cookie", "")

        status_resp = client.get("/admin/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["admin_auth_enabled"] is True
        assert status_resp.json()["db_backend"] == "sqlite"

        # Header token works even without cookies
        bare_client = TestClient(app)
        assert bare_client.get("/admin/status").status_code == 404
        assert bare_client.get("/admin/status", headers={"X-SFP-Admin-Token": adm_token}).status_code == 200

        # 6. Master password rotation revokes old sessions and requires fresh login
        pw_chg = client.post(
            "/admin/auth/password",
            json={"current_password": "SuperSecretPass!23", "new_password": "RotatedMaster!99"},
        )
        assert pw_chg.status_code == 200
        assert st.authenticate_admin(username="admin", password="SuperSecretPass!23") is None
        assert st.authenticate_admin(username="admin", password="RotatedMaster!99") is not None
        assert client.get("/admin/status").status_code == 404
        assert client.post("/_sfp_master/login", json={"username": "admin", "password": "RotatedMaster!99"}).status_code == 200

        # 7. Live portal path move immediately activates new path and returns 404 on old path
        mv = client.put("/admin/auth/portal-path", json={"portal_path": "/_vault88"})
        assert mv.status_code == 200 and mv.json()["portal_path"] == "/_vault88"
        assert client.get("/_sfp_master").status_code == 404
        # Logout first so GET /_vault88 renders gate rather than 302 redirecting to /admin
        out_resp = client.post("/admin/auth/logout")
        assert out_resp.status_code == 200
        assert client.get("/admin/status").status_code == 404
        assert client.get("/_vault88").status_code == 200

        # 8. Promoted admin private account can also sign into Master portal
        priv = st.register_private_account(username="boss_sim", password="PlayerPass!9", display_name="Boss")
        assert st.authenticate_admin(username="boss_sim", password="PlayerPass!9") is None
        st.update_private_account(int(priv["account_id"]), role="admin")
        boss_login = client.post("/_vault88/login", json={"username": "boss_sim", "password": "PlayerPass!9"})
        assert boss_login.status_code == 200
        assert client.get("/admin/auth/me").json()["username"] == "boss_sim"


def test_rbac_enforcement_rolling_backups_and_plugin_registry(tmp_path: Path) -> None:
    cfg = ServerSettings(
        data_dir=tmp_path / "data",
        assets_dir=tmp_path / "assets",
        certs_dir=tmp_path / "certs",
        routing_mode="multi_domain",
        rolling_backup_keep=2,
    )
    cfg.ensure_dirs()
    # Seed a sample plugin .deb artifact in data/plugins/
    sample_deb = cfg.plugins_dir / "sfp-plugin-quicktown.deb"
    sample_deb.write_bytes(b"!<arch>\ndebian-binary   dummy-deb-payload")

    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. Registered accounts default to 'player' and cannot redeem rewards or push dev telemetry
        reg = client.post(
            "/private/register",
            json={"username": "normie", "password": "secret-password-123"},
        ).json()
        acct = reg["account"]
        tok = acct["auth_token"]
        assert acct["role"] == "player"
        assert acct["is_dev"] is False
        assert acct["is_admin"] is False

        me = client.get(f"/private/me?token={tok}").json()
        assert me["role"] == "player" and me["is_dev"] is False
        assert me["dev_commands"] == []

        red = client.post("/private/redeem-reward", json={"token": tok, "reward_key": "simoleons_250k"})
        assert red.status_code == 403 and red.json()["error"] == "dev_role_required"

        tel = client.post("/private/dev/telemetry", json={"token": tok, "device_id": "d1"})
        assert tel.status_code == 403 and tel.json()["error"] == "dev_role_required"

        # 2. Enqueue broadcast dev command; player heartbeat receives [] while dev receives it
        client.post("/admin/dev/command", json={"target": "all", "type": "refresh_snapshot", "payload": {}})
        hb_player = client.post("/private/heartbeat", json={"token": tok, "elapsed_sec": 30}).json()
        assert hb_player["role"] == "player"
        assert hb_player["dev_commands"] == []

        prom = client.patch(f"/admin/accounts/{acct['account_id']}", json={"role": "dev"})
        assert prom.status_code == 200 and prom.json()["account"]["role"] == "dev"
        hb_dev = client.post("/private/heartbeat", json={"token": tok, "elapsed_sec": 30}).json()
        assert hb_dev["role"] == "dev"
        assert len(hb_dev["dev_commands"]) == 1

        assert client.post("/private/redeem-reward", json={"token": tok, "reward_key": "simoleons_250k"}).status_code == 200

        # 3. Rolling & Full Backups (keep=2 retention enforced)
        for old_name in ("sfp-auto-20250101_000001.zip", "sfp-auto-20250101_000002.zip"):
            p = cfg.backups_dir / old_name
            with zipfile.ZipFile(p, "w") as zf:
                zf.writestr("dummy.txt", old_name)
        cb = client.post("/admin/backups/create")
        assert cb.status_code == 200 and cb.json()["ok"] is True
        bks = client.get("/admin/backups").json()["backups"]
        assert len(bks) == 2
        assert bks[0]["filename"].startswith("sfp-auto-202")
        dl = client.get(f"/admin/backups/{bks[0]['filename']}")
        assert dl.status_code == 200 and dl.content[:2] == b"PK"

        full_dl = client.get("/admin/backup/download")
        assert full_dl.status_code == 200 and full_dl.content[:2] == b"PK"

        # 4. Plugin registry + /private/plugins + /tweak/plugins/{filename}
        adm_plugs = client.get("/admin/plugins").json()["plugins"]
        qt = next(p for p in adm_plugs if p["plugin_id"] == "com.sfp.plugin.quicktown")
        assert qt["enabled"] is True

        p_list = client.get(f"/private/plugins?platform=ios&token={tok}").json()
        assert any(p["plugin_id"] == "com.sfp.plugin.quicktown" and p["allowed"] is True for p in p_list["plugins"])

        deb_dl = client.get("/tweak/plugins/sfp-plugin-quicktown.deb")
        assert deb_dl.status_code == 200 and deb_dl.content.startswith(b"!<arch>")

        # Disabling plugin hides it from /private/plugins and returns 404 on /tweak/plugins/
        assert client.patch("/admin/plugins/com.sfp.plugin.quicktown", json={"enabled": False}).status_code == 200
        assert client.get("/tweak/plugins/sfp-plugin-quicktown.deb").status_code == 404
        assert client.get("/tweak/plugins/../etc/passwd").status_code == 404


def test_postgresql16_schema_isolated_parity(tmp_path: Path) -> None:
    """Verify ServerStorage works cleanly against live PostgreSQL 16 inside a temporary isolated schema."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    pg_url = ""
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("SFP_DATABASE_URL="):
                pg_url = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not pg_url:
        pytest.skip("SFP_DATABASE_URL not configured in .env")

    import psycopg

    schema_name = f"sfp_test_{secrets.token_hex(4)}"
    sep = "&" if "?" in pg_url else "?"
    opts = quote_plus(f"-csearch_path={schema_name}")
    scoped_url = f"{pg_url}{sep}options={opts}"

    with psycopg.connect(pg_url, autocommit=True) as admin_conn:
        admin_conn.execute(f"CREATE SCHEMA {schema_name}")

    try:
        st = ServerStorage(Path("/tmp/unused_pg_parity.db"), database_url=scoped_url)
        try:
            assert st.db_backend == "postgresql"
            acct = st.register_private_account(username="pgtester", password="secret-pg-password", display_name="PG Tester")
            assert acct["role"] == "player"
            updated = st.update_private_account(int(acct["account_id"]), role="admin")
            assert updated is not None and updated["role"] == "admin"

            st.ensure_admin_user("pgmaster", "MasterPGPass!2", role="admin")
            assert st.authenticate_admin(username="pgmaster", password="MasterPGPass!2") is not None
            sess = st.create_admin_session(username="pgmaster", role="admin")
            assert st.get_admin_session(sess["token"]) is not None

            plugin = st.upsert_plugin(
                plugin_id="com.sfp.plugin.pgcheck",
                name="PG Check",
                version="2.3.0",
                platform="ios",
                required_role="dev",
                filename="pgcheck.deb",
            )
            assert plugin["required_role"] == "dev"
            exported = st.export_backup(tmp_path)
            assert (tmp_path / exported).is_file()
        finally:
            st.close()
    finally:
        with psycopg.connect(pg_url, autocommit=True) as admin_conn:
            admin_conn.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")
