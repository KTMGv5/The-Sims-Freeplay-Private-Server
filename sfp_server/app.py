"""Unified FastAPI application for The Sims FreePlay v5.26.1 private server.

Supports both:
- `multi_domain` mode: preserves original EA/Cloudcell/SKUM/ADC hostnames
  (via the bundled MITM proxy or DNS/hosts + SNI HTTPS server).
- `single_host` mode: serves all Cloudcell, Synergy, Time, and CDN endpoints
  from a single host/port for patched IPAs.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from sfp_server import __version__
from sfp_server.admin.routes import create_admin_router
from sfp_server.cdn.routes import _safe_join, _serve_file_with_range, create_cdn_router
from sfp_server.cloudcell.routes import create_cloudcell_router
from sfp_server.cloudcell.sync import CloudcellSyncHandler
from sfp_server.config import ServerSettings
from sfp_server.private.routes import create_private_router
from sfp_server.storage import ServerStorage
from sfp_server.synergy.routes import create_synergy_router
from sfp_server.tls.ca import CertificateAuthority, build_ios_mobileconfig
from sfp_server.vpn.routes import create_vpn_router, is_local_or_vpn_client

logger = logging.getLogger("sfp.app")


def create_app(settings: ServerSettings | None = None) -> FastAPI:
    cfg = settings or ServerSettings()
    cfg.ensure_dirs()
    storage = ServerStorage(cfg.db_path)
    # Restore any Playtime Economy overrides saved via the Admin Panel
    saved_kv = storage.get_all_kv()
    for field_name, min_val in (
        ("playtime_points_per_minute", 0),
        ("playtime_points_per_usd", 1),
        ("playtime_starter_points", 0),
    ):
        if field_name in saved_kv:
            try:
                setattr(cfg, field_name, max(min_val, int(saved_kv[field_name])))
            except ValueError:
                pass
    sync_handler = CloudcellSyncHandler(cfg, storage)
    ca = CertificateAuthority(cfg.certs_dir)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info(
            "Sims FreePlay v%s private server starting (mode=%s, manifest=%d, assets=%s)",
            cfg.app_version,
            cfg.routing_mode,
            cfg.manifest_version,
            cfg.assets_dir,
        )
        yield
        storage.close()

    app = FastAPI(
        title="The Sims FreePlay v5.26.1 Private Server",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.storage = storage
    app.state.ca = ca

    # Middleware: inject X-Request-Start on EVERY response (needed by CC_ServerTimeManager)
    # and log incoming requests to SQLite for live iOS debugging.
    @app.middleware("http")
    async def time_and_capture_middleware(request: Request, call_next):
        path = request.url.path
        is_internal_portal = path.startswith("/admin") or path.startswith("/vpn")
        if is_internal_portal:
            client_ip = request.client.host if request.client else None
            if not is_local_or_vpn_client(client_ip):
                return Response(
                    content='{"detail":"Restricted to local LAN and VPN connections only."}',
                    status_code=403,
                    media_type="application/json",
                )

        req_body = b""
        if cfg.capture_traffic and not is_internal_portal:
            req_body = await request.body()

        response: Response = await call_next(request)

        # Always supply X-Request-Start if not already explicitly set
        if "x-request-start" not in response.headers:
            response.headers["X-Request-Start"] = f"{cfg.current_server_time():.6f}"

        if cfg.capture_traffic and not is_internal_portal:
            host = request.headers.get("host", "")
            note = getattr(request.state, "capture_note", "")
            resp_len_hdr = response.headers.get("content-length")
            resp_size = int(resp_len_hdr) if resp_len_hdr and resp_len_hdr.isdigit() else 0
            storage.log_traffic(
                method=request.method,
                host=host,
                path=request.url.path,
                query=request.url.query,
                status_code=response.status_code,
                req_size=len(req_body),
                resp_size=resp_size,
                note=note,
                req_preview=req_body[: cfg.capture_max_body_bytes],
            )
        return response

    # Mount protocol, VPN portal & admin routers
    app.include_router(create_cloudcell_router(sync_handler))
    app.include_router(create_synergy_router(cfg, storage))
    app.include_router(create_cdn_router(cfg))
    app.include_router(create_private_router(cfg, storage))
    app.include_router(create_admin_router(cfg, storage))
    app.include_router(create_vpn_router(cfg, storage, ca))

    # ------------------------------------------------------------------
    # iOS Root CA & Profile download endpoints (installable directly in Safari)
    # ------------------------------------------------------------------
    @app.get("/ca.crt", tags=["tls"])
    async def download_ca_cert() -> Response:
        ca.ensure_ca()
        return Response(
            content=ca.ca_cert_der(),
            media_type="application/x-x509-ca-cert",
            headers={"Content-Disposition": 'attachment; filename="SimsFreePlay-Private-CA.crt"'},
        )

    @app.get("/profile.mobileconfig", tags=["tls"])
    async def download_ios_profile() -> Response:
        ca.ensure_ca()
        xml_bytes = build_ios_mobileconfig(
            ca_der=ca.ca_cert_der(),
            display_name="Sims FreePlay 5.26.1 Private Server CA",
        )
        return Response(
            content=xml_bytes,
            media_type="application/x-apple-aspen-config",
            headers={
                "Content-Disposition": 'attachment; filename="SimsFreePlay-Private-CA.mobileconfig"'
            },
        )

    # ------------------------------------------------------------------
    # Root & Host-aware CDN fallback (e.g. ping1.tnt-ea.com, cdn.adc.eamobile.com)
    # ------------------------------------------------------------------
    @app.api_route("/", methods=["GET", "HEAD", "POST"])
    async def root_handler(request: Request) -> Response:
        host = request.headers.get("host", "").split(":")[0].lower()
        if "draper." in host or host.endswith(".popcap.com"):
            request.state.capture_note = f"Draper ad server blocked ({request.method} /)"
            return Response(
                status_code=200,
                content=b"" if request.method == "HEAD" else b'{"ads":[],"campaigns":[]}',
                media_type="application/json",
            )
        if "ping" in host or "tnt-ea" in host or "firemonkeys" in host:
            return Response(status_code=200, content=b"" if request.method == "HEAD" else b"OK")
        if request.method == "HEAD":
            return Response(status_code=200)
        if request.method == "POST":
            return Response(status_code=405, content=b"Method Not Allowed")
        return Response(
            status_code=200,
            media_type="application/json",
            content=(
                f'{{"service":"sims-freeplay-5261-private-server","mode":"{cfg.routing_mode}",'
                f'"ca_cert":"/ca.crt","ios_profile":"/profile.mobileconfig",'
                f'"admin_ui":"/admin","admin_status":"/admin/status"}}'
            ).encode("utf-8"),
        )

    @app.get("/android/sfp-private.apk", tags=["android"])
    async def download_android_apk() -> Response:
        apk_path = cfg.data_dir / "android" / "sfp-v119-private.apk"
        if not apk_path.is_file():
            return Response(status_code=404, content=b"Patched Android APK not built yet")
        return Response(
            content=apk_path.read_bytes(),
            media_type="application/vnd.android.package-archive",
            headers={"Content-Disposition": 'attachment; filename="sfp-v119-private.apk"'},
        )

    @app.api_route("/{fallback_path:path}", methods=["GET", "HEAD", "POST"])
    async def host_aware_asset_fallback(request: Request, fallback_path: str) -> Response:
        host = request.headers.get("host", "").split(":")[0].lower()
        # Modern Glu/EA telemetry & identity endpoints (v119+)
        if host.endswith(".glulive.com") or host.endswith(".ea-mct-live.com"):
            request.state.capture_note = f"Glu/EA stub ({request.method} /{fallback_path})"
            return Response(
                status_code=200,
                content=b"" if request.method == "HEAD" else b"{}",
                media_type="application/json",
            )
        # Block PopCap/EA Draper interstitial ad servers so retired VIP upsell popups never appear
        if "draper." in host or host.endswith(".popcap.com"):
            request.state.capture_note = f"Draper ad server blocked ({request.method} /{fallback_path})"
            return Response(
                status_code=200,
                content=b"" if request.method == "HEAD" else b'{"ads":[],"campaigns":[]}',
                media_type="application/json",
            )

        # Host-based routing for ADC / Cloudcell Assets CDN in multi-domain mode
        if "adc" in host or "assets.cloudcell" in host:
            for sub in ("adc", "fm-0036"):
                target = _safe_join(cfg.assets_dir / sub, fallback_path)
                if target is not None and target.is_file():
                    request.state.capture_note = f"CDN host={host} HIT {fallback_path}"
                    return _serve_file_with_range(request, target)
            request.state.capture_note = f"CDN host={host} MISS {fallback_path}"
            return Response(status_code=404, content=b"Not Found")

        if "ping" in host or "tnt-ea" in host:
            return Response(status_code=200, content=b"" if request.method == "HEAD" else b"OK")

        if host.startswith("help.firemonkeys."):
            player_id = request.query_params.get("player_id", "unknown")
            request.state.capture_note = f"Help page player_id={player_id}"
            html = (
                "<!doctype html><html><body style='font-family:-apple-system,sans-serif;padding:24px;'>"
                "<h2>The Sims FreePlay v5.26.1 Private Server</h2>"
                f"<p>Connected locally as Cloudcell Player <b>#{player_id}</b>.</p>"
                "<p>Use your server's <code>/admin</code> dashboard to manage players, gifts, and saves.</p>"
                "</body></html>"
            )
            return Response(
                status_code=200,
                content=b"" if request.method == "HEAD" else html.encode("utf-8"),
                media_type="text/html",
            )

        request.state.capture_note = f"UNHANDLED GET host={host} path=/{fallback_path}"
        return Response(status_code=404, content=b"Not Found")

    return app
