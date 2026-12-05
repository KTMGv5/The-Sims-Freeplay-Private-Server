"""Admin REST API and Web Dashboard for managing players, gifts, messages, saves, and server state."""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import secrets
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from sfp_server import __version__
from sfp_server.cdn.game_tweaks import (
    BASE_TWEAK_FILES,
    DEFAULT_TWEAKS_CONFIG,
    GAME_TWEAK_PRESETS,
    _read_manifest_meta,
    apply_game_tweaks_to_datapush,
    get_world_weather,
    normalize_tweaks_config,
    set_world_weather,
)
from sfp_server.config import GAME_DOMAINS, ServerSettings
from sfp_server.storage import ServerStorage
from sfp_server.ui_compat import apply_ui_classes
from sfp_server.vpn.routes import require_local_access

_UI_HTML_PATH = Path(__file__).resolve().parent / "ui.html"
_SAFE_SLOT_KEY_RE = re.compile(r"^[a-zA-Z0-9._-]{1,64}$")
_SAFE_CRASH_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{1,128}\.txt$")

# Known stock v5.26.1 DLC pack metadata (MD5s of dist/assets/asset_list_*.txt)
STOCK_5261_PACKS: tuple[dict[str, Any], ...] = (
    {
        "list_name": "asset_list_dlc_postlevel10.txt",
        "pack_name": "4223f0f44d4eff6953495ea9a5adbc3a.bin",
        "files": 41,
        "approx_mb": 14.80,
        "description": "Post-Lv10 streaming & hobby thumbnails",
    },
    {
        "list_name": "asset_list_dlc_postlevel10_models.txt",
        "pack_name": "b76205d0d0a7ddc102efa354a38806aa.bin",
        "files": 2915,
        "approx_mb": 76.53,
        "description": "Post-Lv10 3D models & animations",
    },
    {
        "list_name": "asset_list_dlc_postlevel10_sku_texture_pvrtc.txt",
        "pack_name": "43317168f1fd89bdcc25f27396c08693.bin",
        "files": 3280,
        "approx_mb": 157.99,
        "description": "Post-Lv10 iOS PVRTC textures",
    },
    {
        "list_name": "asset_list_dlc_postlevel10_sound.txt",
        "pack_name": "59fbc36fc559613c8445d3cd392808dc.bin",
        "files": 19,
        "approx_mb": 5.83,
        "description": "Post-Lv10 & holiday MP3 music",
    },
    {
        "list_name": "asset_list_dlcbridging_models.txt",
        "pack_name": "634f6b0c628dcd397f9f08c91867c7ba.bin",
        "files": 3,
        "approx_mb": 0.02,
        "description": "Bridging models",
    },
    {
        "list_name": "asset_list_dlcbridging_sku_texture_pvrtc.txt",
        "pack_name": "436d0369d8451025db81be67192d891f.bin",
        "files": 24,
        "approx_mb": 2.36,
        "description": "Bridging PVRTC textures",
    },
)


class TimeControlRequest(BaseModel):
    time_offset_seconds: float | None = None
    frozen_unix_time: float | None = None
    unfreeze: bool = False


class ConfigUpdateRequest(BaseModel):
    app_upgrade_mode: int | None = None
    routing_mode: str | None = None
    public_base_url: str | None = None


class MemberUpdateRequest(BaseModel):
    display_name: str | None = None
    notes: str | None = None


class GiftCreateRequest(BaseModel):
    simoleons: int = 0
    lifepoints: int = 0
    socialpoints: int = 0
    vippoints: int = 0
    rainbowcakes: int = 0
    town_value: int = 0
    custom_spec: str = ""
    title: str = "Private Server Gift"
    message: str = "Enjoy your rewards!"


class MessageCreateRequest(BaseModel):
    member_id: int | None = None
    title: str = "Server Notice"
    body: str = ""
    html_body: str = ""


class CloneSaveRequest(BaseModel):
    target_member_id: int
    target_slot_key: str | None = None


class PrivateAccountUpdateRequest(BaseModel):
    display_name: str | None = None
    playtime_points: int | None = None
    delta_points: int | None = None
    new_password: str | None = None
    member_id: int | None = None


class PlaytimeConfigRequest(BaseModel):
    playtime_points_per_minute: int | None = None
    playtime_points_per_usd: int | None = None
    playtime_starter_points: int | None = None


class StorePriceOverrideRequest(BaseModel):
    product_id: str
    points_cost: int
    title: str = ""
    description: str = ""


class GameTweaksUpdateRequest(BaseModel):
    preset: str | None = None
    baby_time_sec: int | None = None
    egg_time_sec: int | None = None
    action_time_scale: float | None = None
    build_time_scale: float | None = None
    motive_decay_scale: float | None = None
    career_income_mult: float | None = None
    xp_multiplier: float | None = None
    daily_reward_pct: float | None = None
    cupcake_lp_cost: int | None = None
    move_speed_multiplier: float | None = None
    camera_unlock: bool | None = None
    refund_percent: int | None = None
    vip_points_scale: float | None = None
    free_age_control: bool | None = None
    debloat_ads_telemetry: bool | None = None
    zero_lp_quick_complete: bool | None = None
    vip_double_drops: bool | None = None
    custom_branding: bool | None = None
    unlock_specials_store: bool | None = None


class WorldWeatherUpdateRequest(BaseModel):
    enabled: bool | None = None
    weather: str | None = None
    time_of_day: str | None = None


def compile_reward_spec(body: GiftCreateRequest) -> str:
    """Compile structured currency amounts + optional raw spec into the exact v5.26.1 reward string.

    Verified from `0x6c2cd8` & `0x6c1c9c` in SIMS3_UNIVERSAL v5.26.1:
    comma-separated `key:value` pairs using exact string-table keys:
    `simoleons`, `lifepoints`, `socialpoints`, `vippoints`, `rainbowcakes`,
    `town_value`, `object`, `trigger_add`, `trigger_remove`, `mtx`.
    """
    parts: list[str] = []
    field_map = (
        ("simoleons", body.simoleons),
        ("lifepoints", body.lifepoints),
        ("socialpoints", body.socialpoints),
        ("vippoints", body.vippoints),
        ("rainbowcakes", body.rainbowcakes),
        ("town_value", body.town_value),
    )
    for key, amount in field_map:
        if amount > 0:
            parts.append(f"{key}:{amount}")

    custom = body.custom_spec.strip()
    if custom:
        for token in custom.split(","):
            tok = token.strip()
            if tok:
                if ":" not in tok:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid custom reward token '{tok}' (expected key:value, e.g. object:my_item)",
                    )
                parts.append(tok)

    if not parts:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one positive currency amount or a custom key:value reward spec.",
        )
    return ",".join(parts)


def _enrich_member(row: dict[str, Any]) -> dict[str, Any]:
    """Parse Cloudcell `device_info` pipe-delimited metadata for clean display in the Admin UI."""
    info = (row.get("device_info") or row.get("client_key") or "").strip()
    parts = info.split("|")
    parsed = {
        "bundle_id": parts[0] if len(parts) > 0 else "",
        "mac": parts[1] if len(parts) > 1 else "",
        "idfv": parts[2] if len(parts) > 2 else "",
        "platform": parts[3] if len(parts) > 3 else "",
        "model": parts[4] if len(parts) > 4 else "",
        "os_version": parts[5] if len(parts) > 5 else "",
    }
    return {**row, "parsed": parsed}


def create_admin_router(cfg: ServerSettings, storage: ServerStorage) -> APIRouter:
    router = APIRouter(tags=["admin"], dependencies=[Depends(require_local_access)])

    @router.get("/admin", response_class=HTMLResponse)
    @router.get("/admin/", response_class=HTMLResponse)
    async def admin_dashboard(request: Request, ui: str | None = None) -> HTMLResponse:
        if not _UI_HTML_PATH.is_file():
            return HTMLResponse("<h1>Admin UI missing</h1>", status_code=500)
        ua = request.headers.get("user-agent", "")
        return HTMLResponse(apply_ui_classes(_UI_HTML_PATH.read_text(encoding="utf-8"), ua, ui))

    @router.get("/admin/status")
    async def admin_status() -> dict[str, Any]:
        fm_dir = cfg.assets_dir / "fm-0036"
        packs = sorted(p.name for p in fm_dir.glob("*.bin")) if fm_dir.exists() else []
        manifests = sorted(p.name for p in fm_dir.glob("manifest_*")) if fm_dir.exists() else []
        crash_reports_count = 0
        if cfg.crashes_dir.is_dir():
            crash_reports_count = sum(
                1 for p in cfg.crashes_dir.iterdir()
                if p.is_file() and _SAFE_CRASH_ID_RE.match(p.name)
            )
        stock_status = [
            {
                **entry,
                "installed": (fm_dir / entry["pack_name"]).is_file(),
            }
            for entry in STOCK_5261_PACKS
        ]
        ipa_path = cfg.tweak_dir / "sfp-private-5261.ipa"
        deb_path = cfg.tweak_dir / "sfp-private.deb"
        apk_path = cfg.data_dir / "android" / "sfp-v119-private.apk"
        base_dir = cfg.data_dir / "base_sbins"
        base_sbins_ready = all((base_dir / fn).is_file() for fn in BASE_TWEAK_FILES)
        manifest_push_id = None
        manifest_path = fm_dir / "manifest_400"
        if manifest_path.is_file():
            try:
                manifest_push_id, _ = _read_manifest_meta(manifest_path)
            except Exception:
                manifest_push_id = None
        world_weather = get_world_weather(storage)
        return {
            "status": "ok",
            "version": __version__,
            "target_app_version": cfg.app_version,
            "target_bundle_id": cfg.bundle_id,
            "manifest_version": cfg.manifest_version,
            "manifest_data_push_id": manifest_push_id,
            "base_sbins_ready": base_sbins_ready,
            "routing_mode": cfg.routing_mode,
            "public_base_url": cfg.public_base_url,
            "app_upgrade_mode": cfg.app_upgrade_mode,
            "server_time": cfg.current_server_time(),
            "time_offset_seconds": cfg.time_offset_seconds,
            "frozen_unix_time": cfg.frozen_unix_time,
            "playtime_points_per_minute": cfg.playtime_points_per_minute,
            "playtime_points_per_usd": cfg.playtime_points_per_usd,
            "playtime_starter_points": cfg.playtime_starter_points,
            "world_weather": world_weather,
            "tweak_deb_ready": deb_path.is_file(),
            "tweak_deb_kb": round(deb_path.stat().st_size / 1024, 1) if deb_path.is_file() else 0.0,
            "modded_ipa_ready": ipa_path.is_file(),
            "modded_ipa_mb": round(ipa_path.stat().st_size / (1024 * 1024), 1) if ipa_path.is_file() else 0.0,
            "android_apk_ready": apk_path.is_file(),
            "android_apk_mb": round(apk_path.stat().st_size / (1024 * 1024), 1) if apk_path.is_file() else 0.0,
            "crash_reports_count": crash_reports_count,
            "assets_dir": str(cfg.assets_dir),
            "installed_packs": packs,
            "installed_manifests": manifests,
            "stock_packs": stock_status,
            "storage": storage.stats(),
            "intercepted_domains": list(GAME_DOMAINS),
        }

    @router.get("/admin/requests")
    async def admin_requests(limit: int = 50) -> dict[str, Any]:
        return {"requests": storage.recent_traffic(limit=max(1, min(limit, 500)))}

    @router.post("/admin/time")
    async def admin_set_time(body: TimeControlRequest) -> dict[str, Any]:
        if body.unfreeze:
            cfg.frozen_unix_time = None
        if body.frozen_unix_time is not None:
            if not math.isfinite(body.frozen_unix_time) or body.frozen_unix_time < 0:
                raise HTTPException(status_code=400, detail="frozen_unix_time must be a finite non-negative number")
            cfg.frozen_unix_time = body.frozen_unix_time
        if body.time_offset_seconds is not None:
            if not math.isfinite(body.time_offset_seconds):
                raise HTTPException(status_code=400, detail="time_offset_seconds must be a finite number")
            cfg.time_offset_seconds = body.time_offset_seconds
        return {
            "server_time": cfg.current_server_time(),
            "time_offset_seconds": cfg.time_offset_seconds,
            "frozen_unix_time": cfg.frozen_unix_time,
        }

    @router.post("/admin/config")
    async def admin_update_config(body: ConfigUpdateRequest) -> dict[str, Any]:
        if body.app_upgrade_mode is not None:
            if body.app_upgrade_mode not in (0, 1, 2):
                raise HTTPException(status_code=400, detail="app_upgrade_mode must be 0, 1, or 2")
            cfg.app_upgrade_mode = body.app_upgrade_mode
        if body.routing_mode is not None:
            if body.routing_mode not in ("multi_domain", "single_host"):
                raise HTTPException(status_code=400, detail="routing_mode must be multi_domain or single_host")
            cfg.routing_mode = body.routing_mode  # type: ignore[assignment]
        if body.public_base_url is not None:
            cfg.public_base_url = body.public_base_url.strip()
        return {
            "app_upgrade_mode": cfg.app_upgrade_mode,
            "routing_mode": cfg.routing_mode,
            "public_base_url": cfg.public_base_url,
        }

    # ------------------------------------------------------------------
    # Users & Devices management
    # ------------------------------------------------------------------
    @router.get("/admin/users")
    async def list_users() -> dict[str, Any]:
        members = [_enrich_member(m) for m in storage.list_members()]
        synergy = storage.list_synergy_devices()
        return {"members": members, "synergy_devices": synergy}

    @router.patch("/admin/users/{member_id}")
    async def update_user(member_id: int, body: MemberUpdateRequest) -> dict[str, Any]:
        updated = storage.update_member(
            member_id, display_name=body.display_name, notes=body.notes
        )
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Member {member_id} not found")
        return {"member": _enrich_member(updated)}

    @router.delete("/admin/users/{member_id}")
    async def delete_user(member_id: int) -> dict[str, Any]:
        if not storage.delete_member(member_id):
            raise HTTPException(status_code=404, detail=f"Member {member_id} not found")
        return {"deleted": True, "member_id": member_id}

    @router.delete("/admin/synergy-devices/{device_key:path}")
    async def delete_synergy_device(device_key: str) -> dict[str, Any]:
        if not storage.delete_synergy_device(device_key):
            raise HTTPException(status_code=404, detail=f"Synergy device '{device_key}' not found")
        return {"deleted": True, "device_key": device_key}

    # ------------------------------------------------------------------
    # Ad-Hoc Gifts (Simoleons, LP, SP, VIP, Rainbow Cakes, Town Value, Objects)
    # ------------------------------------------------------------------
    @router.get("/admin/gifts")
    async def list_gifts(member_id: int | None = None, limit: int = 100) -> dict[str, Any]:
        return {"gifts": storage.list_adhoc_gifts(member_id=member_id, limit=max(1, min(limit, 500)))}

    @router.post("/admin/users/{member_id}/gifts")
    async def queue_user_gift(member_id: int, body: GiftCreateRequest) -> dict[str, Any]:
        if storage.get_member(member_id) is None:
            raise HTTPException(status_code=404, detail=f"Member {member_id} not found")
        spec = compile_reward_spec(body)
        gift = storage.create_adhoc_gift(
            member_id=member_id,
            reward_spec=spec,
            title=body.title or "Private Server Gift",
            message=body.message or "Enjoy your rewards!",
        )
        return {"gift": gift}

    @router.post("/admin/gifts/broadcast")
    async def broadcast_gift(body: GiftCreateRequest) -> dict[str, Any]:
        spec = compile_reward_spec(body)
        members = storage.list_members()
        if not members:
            raise HTTPException(status_code=400, detail="No registered players to broadcast to.")
        member_ids = [int(m["member_id"]) for m in members]
        count = storage.create_adhoc_gifts_bulk(
            member_ids,
            reward_spec=spec,
            title=body.title or "Server-Wide Gift",
            message=body.message or "Enjoy your rewards!",
        )
        return {"count": count}

    @router.post("/admin/gifts/{gift_id}/requeue")
    async def requeue_gift(gift_id: int) -> dict[str, Any]:
        gift = storage.requeue_adhoc_gift(gift_id)
        if gift is None:
            raise HTTPException(status_code=404, detail=f"Gift {gift_id} not found")
        return {"gift": gift}

    @router.delete("/admin/gifts/{gift_id}")
    async def delete_gift(gift_id: int) -> dict[str, Any]:
        if not storage.delete_adhoc_gift(gift_id):
            raise HTTPException(status_code=404, detail=f"Gift {gift_id} not found")
        return {"deleted": True, "gift_id": gift_id}

    # ------------------------------------------------------------------
    # In-Game Native Announcements (delivered via /private/me & /private/heartbeat)
    # ------------------------------------------------------------------
    @router.get("/admin/messages")
    async def list_messages(limit: int = 50) -> dict[str, Any]:
        return {"messages": storage.list_in_game_messages(limit=max(1, min(limit, 200)))}

    @router.post("/admin/messages")
    async def queue_message(body: MessageCreateRequest) -> dict[str, Any]:
        msg_body = body.body.strip() or body.html_body.strip()
        if not msg_body:
            raise HTTPException(status_code=400, detail="body or html_body cannot be empty")
        if body.member_id is not None and storage.get_member(body.member_id) is None:
            raise HTTPException(status_code=404, detail=f"Member {body.member_id} not found")
        msg = storage.create_in_game_message(
            member_id=body.member_id,
            title=body.title or "Server Notice",
            html_body=msg_body,
        )
        return {"message": msg}

    @router.delete("/admin/messages/{msg_id}")
    async def delete_message(msg_id: int) -> dict[str, Any]:
        if not storage.delete_in_game_message(msg_id):
            raise HTTPException(status_code=404, detail=f"Message {msg_id} not found")
        return {"deleted": True, "msg_id": msg_id}

    # ------------------------------------------------------------------
    # Cloud Saves inspection, download, cloning between devices, and delete
    # ------------------------------------------------------------------
    @router.get("/admin/saves")
    async def list_saves(member_id: int | None = None) -> dict[str, Any]:
        return {"saves": storage.list_cloud_saves(member_id=member_id)}

    @router.get("/admin/saves/{save_id}/download")
    async def download_save_backup(save_id: int) -> Response:
        save = storage.get_cloud_save_by_id(save_id)
        if save is None:
            raise HTTPException(status_code=404, detail=f"Save {save_id} not found")
        saves_root = (cfg.data_dir / "saves").resolve()
        try:
            path = Path(save["file_path"]).resolve()
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=404, detail="Invalid save file path") from exc
        if not path.is_relative_to(saves_root) or not path.is_file():
            raise HTTPException(status_code=404, detail="Save file missing on disk")
        fname = f"sfp-member-{save['member_id']}-{save['slot_key']}.sav"
        return FileResponse(path=path, filename=fname, media_type="application/octet-stream")

    @router.post("/admin/saves/{save_id}/clone")
    async def clone_save(save_id: int, body: CloneSaveRequest) -> dict[str, Any]:
        src = storage.get_cloud_save_by_id(save_id)
        if src is None:
            raise HTTPException(status_code=404, detail=f"Save {save_id} not found")
        if storage.get_member(body.target_member_id) is None:
            raise HTTPException(status_code=404, detail=f"Target member {body.target_member_id} not found")
        saves_root = (cfg.data_dir / "saves").resolve()
        try:
            src_path = Path(src["file_path"]).resolve()
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=404, detail="Invalid source save path") from exc
        if not src_path.is_relative_to(saves_root) or not src_path.is_file():
            raise HTTPException(status_code=404, detail="Source save file missing on disk")

        target_slot = (body.target_slot_key or src["slot_key"]).strip() or "ios"
        if target_slot in (".", "..") or not _SAFE_SLOT_KEY_RE.match(target_slot):
            raise HTTPException(status_code=400, detail="Invalid target_slot_key")
        dest_dir = (saves_root / str(body.target_member_id)).resolve()
        dest_path = (dest_dir / f"{target_slot}.sav").resolve()
        if not dest_path.is_relative_to(saves_root):
            raise HTTPException(status_code=400, detail="Invalid target save path")
        if src_path == dest_path:
            raise HTTPException(status_code=400, detail="Source and destination save slot are identical")

        def _atomic_clone() -> int:
            dest_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = dest_dir / f".{target_slot}.sav.{os.getpid()}.{secrets.token_hex(4)}.tmp"
            shutil.copyfile(src_path, tmp_path)
            os.replace(tmp_path, dest_path)
            return dest_path.stat().st_size

        dest_size = await asyncio.to_thread(_atomic_clone)
        try:
            extra_meta = json.loads(src.get("meta_json") or "{}")
            if not isinstance(extra_meta, dict):
                extra_meta = {}
        except ValueError:
            extra_meta = {}
        cloned = storage.upsert_cloud_save(
            member_id=body.target_member_id,
            slot_key=target_slot,
            file_path=str(dest_path),
            size_bytes=dest_size,
            md5_hex=src["md5_hex"],
            device_name=src["device_name"] or f"Cloned from #{src['member_id']}",
            uploaded_header=src["uploaded_header"],
            savegame_version=src["savegame_version"],
            extra_meta=extra_meta,
        )
        return {"save": cloned}

    @router.delete("/admin/saves/{save_id}")
    async def delete_save(save_id: int) -> dict[str, Any]:
        removed = storage.delete_cloud_save(save_id)
        if removed is None:
            raise HTTPException(status_code=404, detail=f"Save {save_id} not found")
        saves_root = (cfg.data_dir / "saves").resolve()
        try:
            path = Path(removed["file_path"]).resolve()
            if path.is_relative_to(saves_root) and path.is_file():
                path.unlink(missing_ok=True)
        except (ValueError, OSError):
            pass
        return {"deleted": True, "save_id": save_id}

    # ------------------------------------------------------------------
    # Private Accounts, Playtime Points & Playtime Store management
    # ------------------------------------------------------------------
    @router.get("/admin/accounts")
    async def list_private_accounts() -> dict[str, Any]:
        return {
            "accounts": storage.list_private_accounts(),
            "playtime_points_per_minute": cfg.playtime_points_per_minute,
            "playtime_points_per_usd": cfg.playtime_points_per_usd,
            "playtime_starter_points": cfg.playtime_starter_points,
        }

    @router.patch("/admin/accounts/{account_id}")
    async def update_private_account(
        account_id: int, body: PrivateAccountUpdateRequest
    ) -> dict[str, Any]:
        try:
            updated = storage.update_private_account(
                account_id,
                display_name=body.display_name,
                playtime_points=body.playtime_points,
                delta_points=body.delta_points,
                new_password=body.new_password,
                member_id=body.member_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
        return {"account": updated}

    @router.delete("/admin/accounts/{account_id}")
    async def delete_private_account(account_id: int) -> dict[str, Any]:
        if not storage.delete_private_account(account_id):
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
        return {"deleted": True, "account_id": account_id}

    @router.post("/admin/playtime-config")
    async def update_playtime_config(body: PlaytimeConfigRequest) -> dict[str, Any]:
        if body.playtime_points_per_minute is not None:
            cfg.playtime_points_per_minute = max(0, int(body.playtime_points_per_minute))
            storage.set_kv("playtime_points_per_minute", str(cfg.playtime_points_per_minute))
        if body.playtime_points_per_usd is not None:
            cfg.playtime_points_per_usd = max(1, int(body.playtime_points_per_usd))
            storage.set_kv("playtime_points_per_usd", str(cfg.playtime_points_per_usd))
        if body.playtime_starter_points is not None:
            cfg.playtime_starter_points = max(0, int(body.playtime_starter_points))
            storage.set_kv("playtime_starter_points", str(cfg.playtime_starter_points))
        return {
            "playtime_points_per_minute": cfg.playtime_points_per_minute,
            "playtime_points_per_usd": cfg.playtime_points_per_usd,
            "playtime_starter_points": cfg.playtime_starter_points,
        }

    @router.get("/admin/leaderboard")
    async def get_leaderboard(limit: int = 100) -> dict[str, Any]:
        return {"entries": storage.list_leaderboard_enriched(limit=max(1, min(limit, 500)))}

    @router.get("/admin/store/purchases")
    async def list_store_purchases(limit: int = 100) -> dict[str, Any]:
        return {
            "purchases": storage.list_store_purchases(limit=max(1, min(limit, 500))),
            "overrides": storage.list_store_price_overrides(),
        }

    @router.post("/admin/store/overrides")
    async def set_store_override(body: StorePriceOverrideRequest) -> dict[str, Any]:
        if not body.product_id.strip():
            raise HTTPException(status_code=400, detail="product_id required")
        ov = storage.set_store_price_override(
            product_id=body.product_id,
            points_cost=body.points_cost,
            title=body.title,
            description=body.description,
        )
        return {"override": ov}

    @router.delete("/admin/store/overrides/{product_id}")
    async def delete_store_override(product_id: str) -> dict[str, Any]:
        if not storage.delete_store_price_override(product_id):
            raise HTTPException(status_code=404, detail="Override not found")
        return {"deleted": True, "product_id": product_id}

    # ------------------------------------------------------------------
    # Auto-submitted Client Crash Reports (/private/crash-report)
    # ------------------------------------------------------------------
    def _resolve_crash_path(crash_id: str) -> Path:
        if not _SAFE_CRASH_ID_RE.match(crash_id) or crash_id in (".", ".."):
            raise HTTPException(status_code=400, detail="Invalid crash report ID")
        crashes_root = cfg.crashes_dir.resolve()
        try:
            target = (crashes_root / crash_id).resolve()
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail="Invalid crash report path") from exc
        if not target.is_relative_to(crashes_root):
            raise HTTPException(status_code=400, detail="Invalid crash report path")
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"Crash report {crash_id} not found")
        return target

    @router.get("/admin/crashes")
    async def list_crash_reports(limit: int = 50) -> dict[str, Any]:
        capped = max(1, min(int(limit), 200))
        crashes_root = cfg.crashes_dir
        items: list[dict[str, Any]] = []
        if crashes_root.is_dir():
            files: list[tuple[float, Path]] = []
            for p in crashes_root.iterdir():
                if p.is_file() and _SAFE_CRASH_ID_RE.match(p.name):
                    try:
                        st = p.stat()
                        files.append((st.st_mtime, p))
                    except OSError:
                        continue
            files.sort(key=lambda pair: pair[0], reverse=True)
            for mtime, p in files[:capped]:
                try:
                    st = p.stat()
                    with p.open("r", encoding="utf-8", errors="replace") as fh:
                        preview_lines: list[str] = []
                        for line in fh:
                            stripped = line.rstrip("\r\n")
                            if stripped:
                                preview_lines.append(stripped)
                                if len(preview_lines) >= 8:
                                    break
                    items.append(
                        {
                            "id": p.name,
                            "size_bytes": st.st_size,
                            "modified_at": mtime,
                            "preview": "\n".join(preview_lines),
                        }
                    )
                except OSError:
                    continue
        return {"crashes": items, "crashes_dir": str(crashes_root)}

    @router.get("/admin/crashes/{crash_id}")
    async def get_crash_report(crash_id: str, download: bool = False) -> Response:
        target = _resolve_crash_path(crash_id)
        if download:
            return FileResponse(path=target, filename=crash_id, media_type="text/plain; charset=utf-8")
        return PlainTextResponse(content=target.read_text(encoding="utf-8", errors="replace"))

    @router.delete("/admin/crashes/{crash_id}")
    async def delete_crash_report(crash_id: str) -> dict[str, Any]:
        target = _resolve_crash_path(crash_id)
        target.unlink(missing_ok=True)
        return {"deleted": True, "id": crash_id}

    @router.get("/admin/game-tweaks")
    async def get_game_tweaks() -> dict[str, Any]:
        kv = storage.get_all_kv()
        raw_cfg: dict[str, Any] = dict(DEFAULT_TWEAKS_CONFIG)
        saved_json = kv.get("game_tweaks_config")
        if saved_json:
            try:
                parsed = json.loads(saved_json)
                if isinstance(parsed, dict):
                    raw_cfg = normalize_tweaks_config(parsed)
            except ValueError:
                pass
        base_dir = cfg.data_dir / "base_sbins"
        base_ready = all((base_dir / fn).is_file() for fn in BASE_TWEAK_FILES)
        manifest_path = cfg.assets_dir / "fm-0036" / "manifest_400"
        manifest_push_id = None
        if manifest_path.is_file():
            try:
                manifest_push_id, _ = _read_manifest_meta(manifest_path)
            except Exception:
                manifest_push_id = None
        report: dict[str, Any] | None = None
        report_path = cfg.assets_dir / "fm-0036" / "game_tweaks_report.json"
        if report_path.is_file():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except ValueError:
                report = None
        return {
            "config": raw_cfg,
            "presets": GAME_TWEAK_PRESETS,
            "base_sbins_ready": base_ready,
            "manifest_data_push_id": manifest_push_id,
            "report": report,
        }

    @router.post("/admin/game-tweaks")
    async def update_game_tweaks(body: GameTweaksUpdateRequest) -> dict[str, Any]:
        updates = body.model_dump(exclude_none=True)
        kv = storage.get_all_kv()
        current_cfg = dict(DEFAULT_TWEAKS_CONFIG)
        saved_json = kv.get("game_tweaks_config")
        if saved_json:
            try:
                parsed = json.loads(saved_json)
                if isinstance(parsed, dict):
                    current_cfg = normalize_tweaks_config(parsed)
            except ValueError:
                pass
        preset_only = set(updates.keys()) == {"preset"} and str(updates.get("preset") or "").strip().lower() in GAME_TWEAK_PRESETS
        merged = dict(updates) if preset_only else {**current_cfg, **updates}
        norm_cfg = normalize_tweaks_config(merged)

        base_dir = cfg.data_dir / "base_sbins"
        missing = [fn for fn in BASE_TWEAK_FILES if not (base_dir / fn).is_file()]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing base_sbins files ({', '.join(missing)}); export baseline .sb files first.",
            )

        base_sbins = {fn: (base_dir / fn).read_bytes() for fn in BASE_TWEAK_FILES}
        fm_dir = cfg.assets_dir / "fm-0036"
        try:
            summary = await asyncio.to_thread(
                apply_game_tweaks_to_datapush,
                fm_dir,
                base_sbins,
                norm_cfg,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to apply game tweaks: {exc}") from exc

        storage.set_kv("game_tweaks_config", json.dumps(norm_cfg))
        return {"ok": True, **summary}

    @router.get("/admin/weather")
    async def get_admin_weather() -> dict[str, Any]:
        return get_world_weather(storage)

    @router.post("/admin/weather")
    async def update_admin_weather(body: WorldWeatherUpdateRequest) -> dict[str, Any]:
        try:
            state = set_world_weather(storage, body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, **state}

    return router
