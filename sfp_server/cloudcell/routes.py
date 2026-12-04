"""FastAPI routes for Cloudcell sync, server time, and connectivity checks."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from pathlib import Path

from fastapi import APIRouter, Request, Response

from sfp_server.cloudcell.blob import BinaryBlobError
from sfp_server.cloudcell.sync import CloudcellSyncHandler

logger = logging.getLogger("sfp.cloudcell.routes")
_SAFE_SLOT_RE = re.compile(r"[^a-zA-Z0-9._-]")
_LEGACY_EA_HOST_SUFFIXES = (
    "cloudcell.com",
    "eamobile.com",
    "ea.com",
    "akamaized.net",
    "akamaihd.net",
    "tnt-ea.com",
)


def _direct_request_base_url(request: Request) -> str | None:
    """Return `scheme://host` if the client connected directly (IP/custom domain), else None."""
    raw_host = request.headers.get("host", "").strip()
    if not raw_host:
        return None
    hostname = raw_host.split(":", 1)[0].lower()
    if hostname == "testserver" or any(
        hostname == s or hostname.endswith("." + s) for s in _LEGACY_EA_HOST_SUFFIXES
    ):
        return None
    scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
    return f"{scheme}://{raw_host}"

# Valid 1x1 transparent GIF for http://www.firemonkeys.com.au/_.gif
TRANSPARENT_GIF_1X1 = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff"
    b"!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01"
    b"\x00\x00\x02\x02D\x01\x00;"
)


def create_cloudcell_router(sync_handler: CloudcellSyncHandler) -> APIRouter:
    router = APIRouter(tags=["cloudcell"])

    @router.post("/CC_Sync.php")
    async def cc_sync(request: Request) -> Response:
        body = await request.body()
        if not body:
            return Response(status_code=400, content=b"empty sync payload")
        try:
            resp_bytes, parsed_req, member_id = sync_handler.handle_sync(
                body,
                request_base_url=_direct_request_base_url(request),
            )
        except BinaryBlobError as exc:
            logger.warning("Invalid CC_Sync.php payload (%d bytes): %s", len(body), exc)
            return Response(status_code=400, content=f"invalid blob: {exc}".encode("utf-8"))

        subsync_summary = ",".join(
            f"{s.subsync_type}:{s.name}" for s in parsed_req.subsyncs
        )
        request.state.capture_note = (
            f"CC_Sync proto={parsed_req.protocol_version} game={parsed_req.game_id} "
            f"ver={parsed_req.game_version} mid={member_id} subsyncs=[{subsync_summary}]"
        )
        return Response(content=resp_bytes, media_type="application/octet-stream")

    @router.api_route("/time", methods=["POST", "GET", "HEAD"])
    async def server_time(request: Request) -> Response:
        # CC_ServerTimeManager_Class (0xc5aa28) reads the X-Request-Start HTTP header
        # (added automatically by middleware as Unix epoch seconds float).
        now = sync_handler.settings.current_server_time()
        request.state.capture_note = f"CC_ServerTimeManager time={now:.6f}"
        body = b"" if request.method == "HEAD" else f"{now:.6f}\n".encode("ascii")
        return Response(
            content=body,
            media_type="text/plain",
            headers={"X-Request-Start": f"{now:.6f}"},
        )

    @router.api_route("/_.gif", methods=["GET", "HEAD"])
    async def connectivity_gif(request: Request) -> Response:
        request.state.capture_note = "connectivity-check _.gif"
        return Response(
            content=b"" if request.method == "HEAD" else TRANSPARENT_GIF_1X1,
            media_type="image/gif",
            headers={"Cache-Control": "no-cache, no-store"},
        )

    @router.api_route("/ping", methods=["GET", "HEAD", "POST"])
    async def ping_probe(request: Request) -> Response:
        request.state.capture_note = "ea-ping"
        return Response(
            content=b"" if request.method == "HEAD" else b"OK",
            media_type="text/plain",
        )

    @router.api_route("/cc_status", methods=["GET", "HEAD", "POST"])
    async def cc_status_probe(request: Request) -> Response:
        request.state.capture_note = "cloudcell-status"
        return Response(
            content=b"" if request.method == "HEAD" else b"OK",
            media_type="text/plain",
        )

    # ------------------------------------------------------------------
    # Local S3-compatible Cloud Save PUT / GET / HEAD endpoints
    # (target of SubSync 10509 GetUploadUrl and SubSync 10508 GetDownloadUrls)
    # ------------------------------------------------------------------
    @router.put("/cloudsave/upload/{member_id}/{slot_key}")
    async def upload_cloud_save(request: Request, member_id: int, slot_key: str) -> Response:
        safe_slot = _SAFE_SLOT_RE.sub("_", slot_key.strip())[:64] or "ios"
        body = await request.body()
        if not body:
            return Response(status_code=400, content=b"empty save body")

        digest = hashlib.md5(body)
        md5_hex = digest.hexdigest()
        md5_b64 = base64.b64encode(digest.digest()).decode("ascii")

        save_dir = sync_handler.settings.data_dir / "saves" / str(member_id)
        save_dir.mkdir(parents=True, exist_ok=True)
        save_path = save_dir / f"{safe_slot}.sav"
        save_path.write_bytes(body)

        extra_meta = {
            k.lower(): v
            for k, v in request.headers.items()
            if k.lower().startswith("x-amz-meta-")
        }
        has_meta_db = bool(extra_meta.get("x-amz-meta-db"))
        if not has_meta_db:
            extra_meta.setdefault("x-amz-meta-content-md5", md5_b64)
        device_name = extra_meta.get("x-amz-meta-device-name", "")
        uploaded_hdr = extra_meta.get(
            "x-amz-meta-uploaded", str(int(sync_handler.settings.current_server_time()))
        )
        save_ver = extra_meta.get("x-amz-meta-savegame-version-number", "")
        # Extract friendly device-name from SBIN x-amz-meta-db if present (for Admin UI)
        if has_meta_db and not device_name:
            try:
                raw_db = base64.b64decode(extra_meta["x-amz-meta-db"])
                marker = b"device-name\x00"
                pos = raw_db.find(marker)
                if pos != -1:
                    start = pos + len(marker)
                    end = raw_db.find(b"\x00", start)
                    if end > start:
                        device_name = raw_db[start:end].decode("utf-8", errors="ignore")[:64]
            except Exception:
                pass

        sync_handler.storage.upsert_cloud_save(
            member_id=member_id,
            slot_key=safe_slot,
            file_path=str(save_path),
            size_bytes=len(body),
            md5_hex=md5_hex,
            device_name=device_name,
            uploaded_header=uploaded_hdr,
            savegame_version=save_ver,
            extra_meta=extra_meta,
        )
        bonus = sync_handler.storage.award_cloud_save_bonus(
            member_id, bonus_points=25, cooldown_sec=3600
        )
        bonus_note = ""
        if bonus and bonus.get("awarded"):
            bonus_note = f" +{bonus['points']}PT bonus -> {bonus['balance']}PT"
            logger.info(
                "Cloud Save upload bonus: user=%s member=%d +%d PT -> %d PT",
                bonus["username"],
                member_id,
                bonus["points"],
                bonus["balance"],
            )
        request.state.capture_note = (
            f"CloudSave PUT member={member_id} slot={safe_slot} bytes={len(body)} md5={md5_hex[:8]}{bonus_note}"
        )
        return Response(
            status_code=200,
            content=b"",
            headers={"ETag": f'"{md5_hex}"', "Content-MD5": md5_b64},
        )

    @router.api_route("/cloudsave/download/{member_id}/{slot_key}", methods=["GET", "HEAD"])
    async def download_cloud_save(request: Request, member_id: int, slot_key: str) -> Response:
        safe_slot = _SAFE_SLOT_RE.sub("_", slot_key.strip())[:64] or "ios"
        save = sync_handler.storage.get_cloud_save(member_id, safe_slot)
        if save is None:
            request.state.capture_note = f"CloudSave MISS member={member_id} slot={safe_slot}"
            return Response(status_code=404, content=b"" if request.method == "HEAD" else b"Not Found")

        save_path = Path(save["file_path"])
        if not save_path.is_file():
            return Response(status_code=404, content=b"" if request.method == "HEAD" else b"Save file missing on disk")

        raw = save_path.read_bytes()
        digest = hashlib.md5(raw)
        md5_hex = digest.hexdigest()
        md5_b64 = base64.b64encode(digest.digest()).decode("ascii")

        headers: dict[str, str] = {
            "Content-Length": str(len(raw)),
            "ETag": f'"{md5_hex}"',
            "Content-MD5": md5_b64,
        }
        stored_meta: dict[str, Any] = {}
        try:
            parsed_meta = json.loads(save.get("meta_json") or "{}")
            if isinstance(parsed_meta, dict):
                stored_meta = parsed_meta
        except (TypeError, ValueError):
            pass

        if stored_meta.get("x-amz-meta-db"):
            # Echo the exact SBIN metadata blob uploaded by v5.26.1 (contains Base64
            # content-md5, device-name, uploaded timestamp, version, platform, tiny-build).
            # Do NOT inject a synthetic hex x-amz-meta-content-md5 header, which would
            # overwrite the Base64 MD5 and trigger "MD5 mismatch in downloaded file."
            headers["x-amz-meta-db"] = str(stored_meta["x-amz-meta-db"])
        else:
            headers["x-amz-meta-content-md5"] = md5_b64
            for k, v in stored_meta.items():
                if (
                    isinstance(k, str)
                    and isinstance(v, str)
                    and k.lower().startswith("x-amz-meta-")
                    and k.lower() != "x-amz-meta-content-md5"
                ):
                    headers[k] = v
            if save.get("device_name"):
                headers.setdefault("x-amz-meta-device-name", str(save["device_name"]))
            if save.get("uploaded_header"):
                headers.setdefault("x-amz-meta-uploaded", str(save["uploaded_header"]))
            if save.get("savegame_version"):
                headers.setdefault("x-amz-meta-savegame-version-number", str(save["savegame_version"]))

        request.state.capture_note = (
            f"CloudSave {request.method} member={member_id} slot={safe_slot} bytes={len(raw)}"
        )
        return Response(
            status_code=200,
            content=b"" if request.method == "HEAD" else raw,
            media_type="application/octet-stream",
            headers=headers,
        )

    return router
