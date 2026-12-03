"""FastAPI CDN routes for DLC manifests, `.bin` asset packs (HTTP Range), and SKUM/ADC assets."""

from __future__ import annotations

import email.utils
import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from sfp_server.cdn.sbin import build_empty_manifest_sb
from sfp_server.config import ServerSettings

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_DEFAULT_EMPTY_MANIFEST_SB = build_empty_manifest_sb()
_STREAM_CHUNK_SIZE = 65536


def _iter_file_range(file_path: Path, start: int, length: int):
    """Stream `length` bytes from `file_path` starting at `start` in 64 KiB chunks."""
    with file_path.open("rb") as fh:
        fh.seek(start)
        remaining = length
        while remaining > 0:
            chunk = fh.read(min(_STREAM_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _safe_join(root: Path, rel_path: str) -> Path | None:
    """Resolve `rel_path` strictly inside `root`, preventing path traversal."""
    clean = rel_path.lstrip("/")
    if not clean or ".." in Path(clean).parts:
        return None
    resolved_root = root.resolve()
    candidate = (resolved_root / clean).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None
    return candidate


def _serve_file_with_range(request: Request, file_path: Path) -> Response:
    """Serve a local file with `Last-Modified`, `If-Modified-Since`, `HEAD`, and `Range` (206)."""
    if not file_path.is_file():
        return Response(status_code=404, content=b"Not Found")

    st = file_path.stat()
    file_size = st.st_size
    last_mod = email.utils.formatdate(st.st_mtime, usegmt=True)
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"

    base_headers = {
        "Accept-Ranges": "bytes",
        "Last-Modified": last_mod,
        "Cache-Control": "public, max-age=3600",
    }

    # Handle If-Modified-Since (used by Manifest downloader at 0x8f7858)
    ims = request.headers.get("if-modified-since")
    if ims:
        try:
            ims_dt = email.utils.parsedate_to_datetime(ims)
            if int(st.st_mtime) <= int(ims_dt.timestamp()):
                return Response(status_code=304, headers=base_headers)
        except (TypeError, ValueError):
            pass

    range_header = request.headers.get("range")
    if range_header:
        m = _RANGE_RE.match(range_header.strip())
        if not m:
            return Response(
                status_code=416,
                headers={**base_headers, "Content-Range": f"bytes */{file_size}"},
            )
        start_s, end_s = m.group(1), m.group(2)
        if not start_s and not end_s:
            return Response(
                status_code=416,
                headers={**base_headers, "Content-Range": f"bytes */{file_size}"},
            )
        if start_s and end_s:
            start, end = int(start_s), int(end_s)
        elif start_s:
            start, end = int(start_s), file_size - 1
        else:
            suffix = int(end_s)
            start, end = max(0, file_size - suffix), file_size - 1

        if start >= file_size or end < start:
            return Response(
                status_code=416,
                headers={**base_headers, "Content-Range": f"bytes */{file_size}"},
            )
        end = min(end, file_size - 1)
        length = end - start + 1

        headers = {
            **base_headers,
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(length),
        }
        if request.method == "HEAD":
            return Response(status_code=206, media_type=content_type, headers=headers)

        return StreamingResponse(
            _iter_file_range(file_path, start, length),
            status_code=206,
            media_type=content_type,
            headers=headers,
        )

    headers = {**base_headers, "Content-Length": str(file_size)}
    if request.method == "HEAD":
        return Response(status_code=200, media_type=content_type, headers=headers)

    return StreamingResponse(
        _iter_file_range(file_path, 0, file_size),
        status_code=200,
        media_type=content_type,
        headers=headers,
    )


def create_cdn_router(settings: ServerSettings) -> APIRouter:
    router = APIRouter(tags=["cdn"])

    def _fm_root() -> Path:
        return settings.assets_dir / "fm-0036"

    def _skum_root() -> Path:
        return settings.assets_dir / "skumasset" / "gameasset"

    def _adc_root() -> Path:
        return settings.assets_dir / "adc"

    def _sfp_live_root() -> Path:
        return settings.assets_dir / "sfp-live"

    @router.api_route("/sfp/live/{asset_path:path}", methods=["GET", "HEAD"])
    @router.api_route("/sfp/stage/{asset_path:path}", methods=["GET", "HEAD"])
    async def serve_sfp_live(request: Request, asset_path: str) -> Response:
        # Modern DataPush CDN endpoint used by v119+ (firemonkeys.akamaized.net/sfp/live).
        target = _safe_join(_sfp_live_root(), asset_path)
        if target is None:
            return Response(status_code=400, content=b"Invalid path")
        if target.is_file():
            request.state.capture_note = f"CDN sfp-live HIT {asset_path}"
            return _serve_file_with_range(request, target)
        request.state.capture_note = f"CDN sfp-live MISS {asset_path}"
        return Response(status_code=404, content=b"Not Found")

    @router.api_route("/fm-0036/{asset_path:path}", methods=["GET", "HEAD"])
    @router.api_route("/stage/fm-0036/{asset_path:path}", methods=["GET", "HEAD"])
    async def serve_fm0036(request: Request, asset_path: str) -> Response:
        # Handles:
        # - manifest_400 / manifest_400_<lang> (404 cleanly tells client "no datapush update")
        # - manifest_house_template_400
        # - <32-char-md5>.bin DLC asset packs with HTTP Range (206) support
        target = _safe_join(_fm_root(), asset_path)
        if target is None:
            return Response(status_code=400, content=b"Invalid path")
        if target.is_file():
            request.state.capture_note = f"CDN fm-0036 HIT {asset_path}"
            return _serve_file_with_range(request, target)
        request.state.capture_note = f"CDN fm-0036 MISS {asset_path}"
        return Response(status_code=404, content=b"Not Found")

    @router.api_route("/skumasset/gameasset/{asset_path:path}", methods=["GET", "HEAD"])
    async def serve_skum_gameasset(request: Request, asset_path: str) -> Response:
        target = _safe_join(_skum_root(), asset_path)
        if target is None:
            return Response(status_code=400, content=b"Invalid path")
        if target.is_file():
            request.state.capture_note = f"CDN skumasset HIT {asset_path}"
            return _serve_file_with_range(request, target)
        # Fallback: check fm-0036 folder as well
        alt = _safe_join(_fm_root(), asset_path)
        if alt is not None and alt.is_file():
            request.state.capture_note = f"CDN skumasset->fm-0036 HIT {asset_path}"
            return _serve_file_with_range(request, alt)
        # Synthesize clean-room empty SBIN v3 manifest.sb when none is installed on disk:
        # AppTimeLayer (0x3da7e8) requires simsfree/data/manifest.sb to return HTTP 200
        # with a valid SBIN root object containing `"files": []` before entering gameplay.
        if asset_path.lstrip("/") == "simsfree/data/manifest.sb":
            request.state.capture_note = "CDN skumasset SYNTHETIC empty SBIN v3 manifest.sb"
            headers = {
                "Accept-Ranges": "bytes",
                "Content-Length": str(len(_DEFAULT_EMPTY_MANIFEST_SB)),
                "Last-Modified": "Sat, 01 Jan 2022 00:00:00 GMT",
                "Cache-Control": "public, max-age=300",
            }
            if request.method == "HEAD":
                return Response(status_code=200, media_type="application/octet-stream", headers=headers)
            return Response(
                status_code=200,
                content=_DEFAULT_EMPTY_MANIFEST_SB,
                media_type="application/octet-stream",
                headers=headers,
            )
        request.state.capture_note = f"CDN skumasset MISS {asset_path}"
        return Response(status_code=404, content=b"Not Found")

    @router.api_route("/adc/{asset_path:path}", methods=["GET", "HEAD"])
    async def serve_adc(request: Request, asset_path: str) -> Response:
        target = _safe_join(_adc_root(), asset_path)
        if target is None:
            return Response(status_code=400, content=b"Invalid path")
        if target.is_file():
            request.state.capture_note = f"CDN adc HIT {asset_path}"
            return _serve_file_with_range(request, target)
        request.state.capture_note = f"CDN adc MISS {asset_path}"
        return Response(status_code=404, content=b"Not Found")

    return router
