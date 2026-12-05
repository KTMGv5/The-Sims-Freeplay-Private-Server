"""Private Server Login, Friends (Party Boat), Playtime Heartbeat, Playtime Store, and Tweak download routes."""

from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timezone
import hashlib
import html
import logging
import os
from pathlib import Path
import re
import secrets
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from sfp_server.cdn.game_tweaks import get_world_weather
from sfp_server.config import ServerSettings, strip_host_port
from sfp_server.private.catalog import resolve_product
from sfp_server.storage import ServerStorage
from sfp_server.ui_compat import UI_HEAD_BOOTSTRAP_SCRIPT, apply_ui_classes

logger = logging.getLogger("sfp.private")


class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""
    member_id: int | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class HeartbeatRequest(BaseModel):
    token: str = ""
    elapsed_sec: int = 60


class StoreCatalogRequest(BaseModel):
    token: str = ""
    product_ids: list[str] = []


class StorePurchaseRequest(BaseModel):
    token: str = ""
    product_id: str
    member_id: int | None = None


class RedeemRewardRequest(BaseModel):
    token: str = ""
    reward_key: str


class CrashReportRequest(BaseModel):
    token: str = ""
    source: str = "signal"
    filename: str = ""
    device_model: str = ""
    ios_version: str = ""
    tweak_version: str = ""
    app_version: str = ""
    signal: str = ""
    crashed_at: str = ""
    report: str


PLAYTIME_REWARD_PACKS: dict[str, dict[str, Any]] = {
    "simoleons_250k": {
        "title": "+250,000 Simoleons",
        "cost": 50,
        "reward_spec": "simoleons:250000",
        "message": "Redeemed +250,000 Simoleons with Playtime Points!",
    },
    "lp_100": {
        "title": "+100 Life Points (LP)",
        "cost": 50,
        "reward_spec": "lifepoints:100",
        "message": "Redeemed +100 Life Points with Playtime Points!",
    },
    "sp_100": {
        "title": "+100 Social Points (SP)",
        "cost": 50,
        "reward_spec": "socialpoints:100",
        "message": "Redeemed +100 Social Points with Playtime Points!",
    },
    "mega_pack": {
        "title": "Mega Pack (1M Simoleons + 500 LP + 500 SP)",
        "cost": 150,
        "reward_spec": "simoleons:1000000,lifepoints:500,socialpoints:500",
        "message": "Redeemed Mega Currency Pack with Playtime Points!",
    },
    "simoleons_1m": {
        "title": "+1,000,000 Simoleons",
        "cost": 120,
        "reward_spec": "simoleons:1000000",
        "message": "Redeemed +1,000,000 Simoleons with Playtime Points!",
    },
    "lp_500": {
        "title": "+500 Life Points (LP)",
        "cost": 150,
        "reward_spec": "lifepoints:500",
        "message": "Redeemed +500 Life Points with Playtime Points!",
    },
    "sp_500": {
        "title": "+500 Social Points (SP)",
        "cost": 150,
        "reward_spec": "socialpoints:500",
        "message": "Redeemed +500 Social Points with Playtime Points!",
    },
    "builder_vault": {
        "title": "Builder Vault (5M Simoleons + 1,000 LP + 1,000 SP + 500 VIP + 25 Cakes)",
        "cost": 250,
        "reward_spec": "simoleons:5000000,lifepoints:1000,socialpoints:1000,vippoints:500,rainbowcakes:25",
        "message": "Redeemed Builder Vault with Playtime Points!",
    },
}


def _extract_token(
    explicit_token: str = "",
    query_token: str = "",
    authorization: str | None = None,
) -> str:
    if explicit_token:
        return explicit_token.strip()
    if query_token:
        return query_token.strip()
    if authorization:
        parts = authorization.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return authorization.strip()
    return ""


def create_private_router(cfg: ServerSettings, storage: ServerStorage) -> APIRouter:
    router = APIRouter(tags=["private"])

    # ------------------------------------------------------------------
    # Private Server Accounts (replaces Apple Game Center via SFPPrivate.dylib)
    # ------------------------------------------------------------------
    @router.post("/private/register")
    async def private_register(body: RegisterRequest, request: Request) -> dict[str, Any]:
        try:
            acct = storage.register_private_account(
                username=body.username,
                password=body.password,
                display_name=body.display_name,
                starter_points=cfg.playtime_starter_points,
                member_id=body.member_id,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        request.state.capture_note = (
            f"Private REGISTER user={acct['username']} gc={acct['gc_player_id']} mid={acct['member_id']}"
        )
        logger.info("Private account registered: %s (%s)", acct["username"], acct["gc_player_id"])
        return {
            "ok": True,
            "account": acct,
            "points_per_minute": cfg.playtime_points_per_minute,
        }

    @router.post("/private/login")
    async def private_login(body: LoginRequest, request: Request) -> dict[str, Any]:
        acct = await asyncio.to_thread(
            storage.authenticate_private_account,
            username=body.username,
            password=body.password,
        )
        if acct is None:
            request.state.capture_note = f"Private LOGIN FAILED user={body.username}"
            return {"ok": False, "error": "Invalid username or password."}
        request.state.capture_note = (
            f"Private LOGIN user={acct['username']} gc={acct['gc_player_id']} pt={acct['playtime_points']}"
        )
        logger.info("Private login: %s (%s, %d PT)", acct["username"], acct["gc_player_id"], acct["playtime_points"])
        return {
            "ok": True,
            "account": acct,
            "points_per_minute": cfg.playtime_points_per_minute,
        }

    @router.get("/private/me")
    async def private_me(
        request: Request,
        token: str = "",
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(query_token=token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            return {"ok": False, "error": "not_authenticated"}
        friends = storage.list_private_friends(exclude_account_id=int(acct["account_id"]))
        ann = storage.pop_pending_announcement_for_account(
            int(acct["account_id"]), acct.get("member_id")
        )
        request.state.capture_note = (
            f"Private ME user={acct['username']} pt={acct['playtime_points']} friends={len(friends)}"
            + (f" ann={ann['id']}" if ann else "")
        )
        resp: dict[str, Any] = {
            "ok": True,
            "account": acct,
            "friends": friends,
            "points_per_minute": cfg.playtime_points_per_minute,
            "world_weather": get_world_weather(storage),
        }
        if ann is not None:
            resp["announcement"] = ann
        return resp

    @router.get("/private/friends")
    async def private_friends(
        request: Request,
        token: str = "",
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(query_token=token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            # Also allow fetching public friend directory cleanly if token omitted
            all_accts = storage.list_private_accounts()
            friends = [
                {
                    "account_id": int(a["account_id"]),
                    "gc_player_id": a["gc_player_id"],
                    "username": a["username"],
                    "display_name": a["display_name"] or a["username"],
                    "member_id": a["member_id"],
                }
                for a in all_accts
            ]
        else:
            friends = storage.list_private_friends(exclude_account_id=int(acct["account_id"]))
        request.state.capture_note = f"Private FRIENDS count={len(friends)}"
        return {"ok": True, "friends": friends}

    # ------------------------------------------------------------------
    # Playtime Heartbeat (awards Playtime Points while playing in town)
    # ------------------------------------------------------------------
    @router.post("/private/heartbeat")
    async def private_heartbeat(
        body: HeartbeatRequest,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(explicit_token=body.token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            return {"ok": False, "error": "not_authenticated"}
        res = storage.record_playtime_heartbeat(
            int(acct["account_id"]),
            elapsed_seconds=body.elapsed_sec,
            points_per_minute=cfg.playtime_points_per_minute,
        )
        if res is None:
            return {"ok": False, "error": "not_authenticated"}
        ann = storage.pop_pending_announcement_for_account(
            int(acct["account_id"]), acct.get("member_id")
        )
        request.state.capture_note = (
            f"Playtime HB user={res['username']} +{res['earned_seconds']}s +{res['earned_points']}PT -> {res['playtime_points']}PT"
            + (f" ann={ann['id']}" if ann else "")
        )
        resp: dict[str, Any] = {
            "ok": True,
            "playtime_seconds": res["playtime_seconds"],
            "playtime_points": res["playtime_points"],
            "earned_seconds": res["earned_seconds"],
            "earned_points": res["earned_points"],
            "points_per_minute": cfg.playtime_points_per_minute,
            "world_weather": get_world_weather(storage),
        }
        if ann is not None:
            resp["announcement"] = ann
        return resp

    @router.get("/private/world")
    async def private_world_state(request: Request) -> dict[str, Any]:
        ww = get_world_weather(storage)
        request.state.capture_note = (
            f"Private WORLD enabled={ww['enabled']} weather={ww['weather']} tod={ww['time_of_day']} rev={ww['revision']}"
        )
        return {"ok": True, "world_weather": ww}

    @router.get("/private/announcements/poll")
    async def private_announcements_poll(
        request: Request,
        token: str = "",
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(query_token=token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            return {"ok": False, "error": "not_authenticated"}
        ann = storage.pop_pending_announcement_for_account(
            int(acct["account_id"]), acct.get("member_id")
        )
        request.state.capture_note = (
            f"Private POLL user={acct['username']}" + (f" ann={ann['id']}" if ann else "")
        )
        return {"ok": True, "announcement": ann, "world_weather": get_world_weather(storage)}

    # ------------------------------------------------------------------
    # Playtime Store (replaces Apple StoreKit SKProductsRequest & SKPaymentQueue)
    # ------------------------------------------------------------------
    @router.post("/private/store/catalog")
    async def private_store_catalog(
        body: StoreCatalogRequest,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(explicit_token=body.token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok) if tok else None
        overrides = {
            row["product_id"]: row for row in storage.list_store_price_overrides()
        }

        def _ov_for(pid: str) -> dict[str, Any] | None:
            bare = pid.removeprefix("com.ea.mtx.")
            return (
                overrides.get(pid)
                or overrides.get(f"com.ea.mtx.{bare}")
                or overrides.get(bare)
            )

        products = [
            resolve_product(
                pid.strip(),
                points_per_usd=cfg.playtime_points_per_usd,
                override=_ov_for(pid.strip()),
            )
            for pid in body.product_ids[:2000]
            if pid and pid.strip()
        ]
        request.state.capture_note = f"Playtime Store CATALOG count={len(products)}"
        return {
            "ok": True,
            "currency": "PT",
            "balance": int(acct["playtime_points"]) if acct else 0,
            "points_per_minute": cfg.playtime_points_per_minute,
            "products": products,
        }

    @router.post("/private/store/purchase")
    async def private_store_purchase(
        body: StorePurchaseRequest,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        clean_pid = body.product_id.strip()
        if not clean_pid:
            raise HTTPException(status_code=400, detail="product_id cannot be empty")
        tok = _extract_token(explicit_token=body.token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            request.state.capture_note = f"Playtime Store PURCHASE denied (not logged in) {clean_pid}"
            return {
                "ok": False,
                "error": "not_authenticated",
                "message": "Please sign into your Private Server account first.",
            }
        override = storage.lookup_store_override(clean_pid)
        item = resolve_product(
            clean_pid,
            points_per_usd=cfg.playtime_points_per_usd,
            override=override,
        )
        eff_mid = int(acct["member_id"]) if acct.get("member_id") else None
        ok, res = storage.purchase_store_item(
            account_id=int(acct["account_id"]),
            product_id=clean_pid,
            points_cost=int(item["points_cost"]),
            item_title=str(item["title"]),
            member_id=eff_mid,
        )
        if not ok:
            request.state.capture_note = (
                f"Playtime Store INSUFFICIENT user={acct['username']} {clean_pid} "
                f"need={res.get('required')} have={res.get('balance')}"
            )
            return {
                "ok": False,
                **res,
                "title": item["title"],
                "points_per_minute": cfg.playtime_points_per_minute,
            }

        receipt_token = str(res["receipt_token"])
        receipt_b64 = base64.b64encode(receipt_token.encode("utf-8")).decode("ascii")
        request.state.capture_note = (
            f"Playtime Store PURCHASED user={acct['username']} {clean_pid} "
            f"-{res['cost']}PT -> {res['balance']}PT tx={res['tx_id']}"
        )
        logger.info(
            "Playtime Store purchase: user=%s sku=%s cost=%d PT remaining=%d PT tx=%d",
            acct["username"],
            clean_pid,
            res["cost"],
            res["balance"],
            res["tx_id"],
        )
        return {
            "ok": True,
            "tx_id": res["tx_id"],
            "receipt_token": receipt_token,
            "receipt_b64": receipt_b64,
            "product_id": clean_pid,
            "title": item["title"],
            "cost": res["cost"],
            "balance": res["balance"],
        }

    @router.post("/private/redeem-reward")
    async def private_redeem_reward(
        body: RedeemRewardRequest,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        tok = _extract_token(explicit_token=body.token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok)
        if acct is None:
            return {
                "ok": False,
                "error": "not_authenticated",
                "message": "Please sign into your Private Server account first.",
            }
        clean_key = body.reward_key.strip()
        pack = PLAYTIME_REWARD_PACKS.get(clean_key)
        if pack is None:
            return {
                "ok": False,
                "error": "unknown_reward",
                "message": f"Unknown reward pack '{clean_key}'.",
            }
        mid = acct.get("member_id")
        if not mid or int(mid) <= 0 or int(mid) >= 2147483647:
            return {
                "ok": False,
                "error": "no_linked_member",
                "message": "Your account has no linked town member ID yet.",
            }
        ok, res = storage.redeem_reward_pack(
            account_id=int(acct["account_id"]),
            member_id=int(mid),
            product_id=f"sfp.reward.{clean_key}",
            points_cost=int(pack["cost"]),
            item_title=str(pack["title"]),
            gift_title=str(pack["title"]),
            reward_spec=str(pack["reward_spec"]),
            message=str(pack["message"]),
        )
        if not ok:
            return {
                "ok": False,
                **res,
                "title": pack["title"],
                "points_per_minute": cfg.playtime_points_per_minute,
            }
        request.state.capture_note = (
            f"Playtime REDEEM user={acct['username']} {clean_key} "
            f"-{res['cost']}PT -> {res['balance']}PT gift=#{res['gift_id']} mid={mid}"
        )
        logger.info(
            "Playtime reward redeemed: user=%s pack=%s (-%d PT -> %d PT) queued gift #%d for member=%d",
            acct["username"],
            clean_key,
            res["cost"],
            res["balance"],
            res["gift_id"],
            mid,
        )
        return {
            "ok": True,
            "reward_key": clean_key,
            "title": pack["title"],
            "cost": res["cost"],
            "balance": res["balance"],
            "gift_id": res["gift_id"],
            "member_id": int(mid),
        }

    # ------------------------------------------------------------------
    # Tweak & Device Setup Portal (/tweak, /install) & Artifact Downloads
    # ------------------------------------------------------------------
    @router.get("/tweak", response_class=HTMLResponse)
    @router.get("/tweak/", response_class=HTMLResponse)
    @router.get("/install", response_class=HTMLResponse)
    async def tweak_setup_page(request: Request, ui: str | None = None) -> HTMLResponse:
        deb_ready = False
        deb_kb = 0.0
        try:
            st = (cfg.tweak_dir / "sfp-private.deb").stat()
            deb_ready = True
            deb_kb = round(st.st_size / 1024, 1)
        except OSError:
            pass
        apk_ready = False
        apk_mb = 0.0
        try:
            apk_st = (cfg.data_dir / "android" / "sfp-v119-private.apk").stat()
            apk_ready = True
            apk_mb = round(apk_st.st_size / (1024 * 1024), 1)
        except OSError:
            pass
        host_only = strip_host_port(request.headers.get("host") or "") or "your-server-ip"
        safe_host_html = html.escape(host_only, quote=True)
        deb_btn = (
            f'<a class="btn primary" href="/tweak/sfp-private.deb">Install iOS Tweak (.deb · {deb_kb} KB)</a>'
            if deb_ready
            else '<div class="warn">Tweak .deb not built yet — run <code>bash tweak/build.sh</code> on the server.</div>'
        )
        ipa_ready = False
        ipa_mb = 0.0
        try:
            ipa_st = (cfg.tweak_dir / "sfp-private-5261.ipa").stat()
            ipa_ready = True
            ipa_mb = round(ipa_st.st_size / (1024 * 1024), 1)
        except OSError:
            pass
        ipa_btn = (
            f'<a class="btn green" href="/tweak/sfp-private-5261.ipa">Download Modded Private Edition IPA ({ipa_mb} MB · No .deb Needed)</a>'
            if ipa_ready
            else '<div class="warn">Standalone modded IPA not built yet — run <code>python tools/build_modded_ipa.py</code>.</div>'
        )
        apk_btn = (
            f'<a class="btn green" href="/tweak/sfp-v119-private.apk">Download Android Patched APK ({apk_mb} MB)</a>'
            if apk_ready
            else '<div class="warn">Android APK not placed in <code>data/android/sfp-v119-private.apk</code> yet.</div>'
        )
        page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<title>Sims FreePlay v5.26.1 Private Server Setup</title>
{UI_HEAD_BOOTSTRAP_SCRIPT}
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; padding:16px; background:#0f172a; color:#f1f5f9; font-family:-apple-system,Helvetica,Arial,sans-serif; font-size:14px; line-height:1.45; }}
  .card {{ max-width:520px; margin:0 auto; background:#1e293b; border:1px solid #334155; border-radius:14px; padding:18px; }}
  h1 {{ margin:0 0 4px; font-size:20px; color:#38bdf8; text-align:center; }}
  p.sub {{ margin:0 0 14px; font-size:12.5px; color:#94a3b8; text-align:center; }}
  .top-bar {{ overflow:hidden; margin-bottom:12px; text-align:center; }}
  .plat-tabs {{ text-align:center; margin-bottom:14px; border-bottom:1px solid #334155; padding-bottom:10px; }}
  .plat-tab {{ display:inline-block; padding:8px 14px; margin:2px 4px; border-radius:8px; border:1px solid #334155; background:#0f172a; color:#cbd5e1; font-size:13px; font-weight:bold; cursor:pointer; }}
  .plat-tab.active {{ background:#0284c7; border-color:#38bdf8; color:#fff; }}
  .plat-pane {{ display:none; }}
  .plat-pane.active {{ display:block; }}
  .step {{ background:#0f172a; border:1px solid #334155; border-radius:10px; padding:12px 14px; margin-bottom:12px; }}
  .step h2 {{ margin:0 0 6px; font-size:14px; color:#fbbf24; }}
  .step p {{ margin:0 0 10px; font-size:12.5px; color:#cbd5e1; line-height:1.4; }}
  a.btn, button.btn {{ display:block; width:100%; text-align:center; text-decoration:none; padding:11px 14px; border-radius:9px; font-weight:bold; font-size:14px; color:#fff; margin-bottom:8px; border:1px solid #475569; background:#334155; cursor:pointer; }}
  a.primary {{ background:#0284c7; border-color:#38bdf8; }}
  a.green {{ background:#15803d; border-color:#22c55e; }}
  a.slate, button.slate {{ background:#334155; font-size:13px; padding:9px 12px; }}
  .row {{ overflow:hidden; }}
  .half {{ width:48.5% !important; float:left; box-sizing:border-box; }}
  .half.r {{ float:right; }}
  .warn {{ background:#7f1d1d; color:#fecaca; padding:10px; border-radius:8px; font-size:13px; margin-bottom:8px; }}
  code {{ background:#020617; padding:2px 5px; border-radius:4px; font-size:12px; color:#7dd3fc; }}
  .foot {{ text-align:center; font-size:11.5px; color:#64748b; margin-top:12px; }}
  .ui-modern body {{ background: radial-gradient(circle at top center, #0c2340 0%, #090e1a 50%, #050811 100%); }}
  .ui-modern .card {{ background: rgba(30, 41, 59, 0.92); box-shadow: 0 20px 44px rgba(0, 0, 0, 0.45); }}
</style>
</head>
<body>
  <div class="card">
    <h1>Sims FreePlay Private Server</h1>
    <p class="sub">v5.26.1 · Android + iOS 5.1.1, 6.1.6 &amp; iOS 8.4.1 Setup</p>

    <div class="top-bar">
      <button type="button" class="btn slate" id="ui-mode-toggle" onclick="sfpToggleUiMode()" style="display:inline-block;width:auto;padding:5px 12px;font-size:12px;margin:0">Classic UI</button>
    </div>

    <div class="plat-tabs">
      <button type="button" class="plat-tab" id="tab-btn-android" onclick="pickSetupPlat('android')">Android Device</button>
      <button type="button" class="plat-tab" id="tab-btn-ios" onclick="pickSetupPlat('ios')">iPhone / iPad (iOS)</button>
    </div>

    <!-- ANDROID SETUP PANE -->
    <div class="plat-pane" id="setup-android">
      <div class="step">
        <h2>1. Install Private Server Android APK (No Ads)</h2>
        <p>Includes ad removal, Skip-Time ads removed, Playtime Store &amp; automatic server routing.</p>
        {apk_btn}
      </div>

      <div class="step">
        <h2>2. Connect Home VPN (Away From Home)</h2>
        <p>Android 12–16+ supports built-in <b>IKEv2/IPSec PSK</b> (zero extra apps), or tap below to download a one-tap <b>strongSwan (.sswan)</b> profile.</p>
        <a class="btn primary" href="/vpn#android">Open Android VPN Setup</a>
        <a class="btn slate" href="/vpn/android.sswan">Download 1-Tap .sswan Profile</a>
      </div>

      <div class="step">
        <h2>3. Optional: Private Root CA (LAN Direct Mode)</h2>
        <p>If playing on home Wi-Fi without VPN using DNS <code>{safe_host_html}</code>, install our Root CA in Android Security settings if prompted.</p>
        <a class="btn slate" href="/ca.crt">Download ca.crt</a>
      </div>
    </div>

    <!-- iOS SETUP PANE -->
    <div class="plat-pane" id="setup-ios">
      <div class="step">
        <h2>1. Point Wi-Fi DNS to this Server</h2>
        <p>In iOS <b>Settings &rarr; Wi-Fi &rarr; (i) &rarr; DNS</b>, set DNS to <code>{safe_host_html}</code> (or use our Home VPN below).</p>
      </div>

      <div class="step">
        <h2>2. Install Private Server Root CA</h2>
        <p>Allows your iPad / iPhone to trust the private Cloudcell &amp; Synergy HTTPS endpoints.</p>
        <a class="btn green" href="/profile.mobileconfig">Install iOS Root CA Profile</a>
        <a class="btn slate" href="/ca.crt">Download Raw ca.crt</a>
      </div>

      <div class="step">
        <h2>3. Install Private Edition (Modded IPA OR Cydia Tweak)</h2>
        <p><b>Option A (All-in-One Modded IPA · iOS 5.1.1 / 6.1.6 / 8.4.1):</b> Install with AppSync Unified (Filza / iFile / Sideload) — includes static engine patches &amp; Private Hub built-in, zero Cydia Substrate tweak needed:</p>
        {ipa_btn}
        <p style="margin-top:10px"><b>Option B (Cydia Tweak .deb for stock IPA):</b> Tap below in Safari, choose <b>Open in Filza</b> (or <b>iFile</b>), tap <b>Install</b>, then relaunch The Sims FreePlay.</p>
        {deb_btn}
        <div class="row">
          <a class="btn slate half" href="/tweak/SFPPrivate.dylib">Raw .dylib</a>
          <a class="btn slate half r" href="/tweak/SFPPrivate.plist">Filter .plist</a>
        </div>
      </div>

      <div class="step">
        <h2>4. Play Away From Home (Home VPN Portal)</h2>
        <p>Install a native iOS L2TP/IPSec VPN profile (zero extra apps) to connect back to this server from any Wi-Fi or cellular network.</p>
        <a class="btn primary" href="/vpn">Open Local VPN Portal</a>
      </div>
    </div>

    <a class="btn slate" href="/admin">Open Server Admin Dashboard</a>
    <div class="foot">Playtime rate: +{cfg.playtime_points_per_minute} PT/min · Starter: {cfg.playtime_starter_points} PT</div>
  </div>
<script>
function pickSetupPlat(p) {{
  var isAnd = (p === "android");
  document.getElementById("tab-btn-android").className = "plat-tab" + (isAnd ? " active" : "");
  document.getElementById("tab-btn-ios").className = "plat-tab" + (isAnd ? "" : " active");
  document.getElementById("setup-android").className = "plat-pane" + (isAnd ? " active" : "");
  document.getElementById("setup-ios").className = "plat-pane" + (isAnd ? "" : " active");
}}
(function() {{
  if (window.sfpSyncUiToggleButton) window.sfpSyncUiToggleButton();
  var plat = document.documentElement.getAttribute("data-platform") || "desktop";
  var h = (window.location.hash || "").toLowerCase();
  pickSetupPlat((plat === "android" || h === "#android") ? "android" : "ios");
}})();
</script>
</body>
</html>"""
        ua = request.headers.get("user-agent", "")
        return HTMLResponse(content=apply_ui_classes(page_html, ua, ui))

    @router.get("/tweak/{filename}")
    async def download_tweak_artifact(filename: str) -> Response:
        allowed = {
            "sfp-private.deb": "application/vnd.debian.binary-package",
            "SFPPrivate.dylib": "application/octet-stream",
            "SFPPrivate.plist": "application/xml",
            "sfp-private-5261.ipa": "application/octet-stream",
            "sfp-v119-private.apk": "application/vnd.android.package-archive",
        }
        if filename not in allowed:
            raise HTTPException(status_code=404, detail="Unknown tweak file")
        target = (
            (cfg.data_dir / "android" / filename)
            if filename.endswith(".apk")
            else (cfg.tweak_dir / filename)
        )
        if not target.is_file():
            detail = (
                f"{filename} is not placed in data/android/ yet."
                if filename.endswith(".apk")
                else f"{filename} has not been built yet. Run tweak/build.sh first."
            )
            raise HTTPException(status_code=404, detail=detail)
        return FileResponse(path=target, filename=filename, media_type=allowed[filename])

    @router.post("/private/crash-report")
    async def private_crash_report(
        body: CrashReportRequest,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        report_text = body.report.strip()
        if not report_text:
            raise HTTPException(status_code=400, detail="report cannot be empty")
        if len(report_text) > 1_048_576:
            report_text = report_text[:1_048_576] + "\n[truncated]\n"

        tok = _extract_token(explicit_token=body.token, authorization=authorization)
        acct = storage.get_private_account_by_token(tok) if tok else None
        username = str(acct["username"]) if acct else "anonymous"
        member_id = str(acct.get("member_id") or "") if acct else ""

        report_hash = hashlib.sha256(report_text.encode("utf-8", errors="replace")).hexdigest()[:12]
        cfg.crashes_dir.mkdir(parents=True, exist_ok=True)
        existing = list(cfg.crashes_dir.glob(f"*_{report_hash}.txt"))
        if existing:
            return {"ok": True, "duplicate": True, "id": existing[0].name}

        def _sanitize_slug(raw: str, default: str) -> str:
            cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw).strip("_")[:32]
            return cleaned or default

        safe_device = _sanitize_slug(body.device_model, "unknown")
        safe_source = _sanitize_slug(body.source, "signal")
        now_utc = datetime.now(timezone.utc)
        ts_utc = now_utc.strftime("%Y%m%d_%H%M%S")
        fname = f"{ts_utc}_{safe_device}_{safe_source}_{report_hash}.txt"
        dest_path = cfg.crashes_dir / fname

        header_lines = [
            f"Received-At: {now_utc.isoformat()}",
            f"Device: {body.device_model or 'unknown'}",
            f"iOS: {body.ios_version or ''}",
            f"Tweak: {body.tweak_version or ''}",
            f"App: {body.app_version or ''}",
            f"Source: {body.source or 'signal'}",
            f"Signal: {body.signal or ''}",
            f"Original-Filename: {body.filename or ''}",
            f"User: {username}",
            f"Member-ID: {member_id}",
            f"Crashed-At: {body.crashed_at or ''}",
            f"SHA256: {report_hash}",
            "",
            "--- REPORT ---",
            report_text,
            "",
        ]
        payload_bytes = "\n".join(header_lines).encode("utf-8", errors="replace")

        def _write_atomic() -> int:
            tmp_path = cfg.crashes_dir / f".{fname}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
            tmp_path.write_bytes(payload_bytes)
            os.replace(tmp_path, dest_path)
            return len(payload_bytes)

        size_bytes = await asyncio.to_thread(_write_atomic)
        request.state.capture_note = f"Crash report saved: {fname}"
        logger.warning(
            "Crash report saved: id=%s device=%s ios=%s source=%s signal=%s bytes=%d",
            fname,
            safe_device,
            body.ios_version or "?",
            safe_source,
            body.signal or "-",
            size_bytes,
        )
        return {"ok": True, "duplicate": False, "id": fname, "size_bytes": size_bytes}

    return router
