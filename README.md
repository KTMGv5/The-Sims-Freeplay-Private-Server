# The Sims FreePlay Private Server (`v5.26.1` iOS + `v119.0.286149` Android)

Clean-room Python (FastAPI + asyncio TLS/SNI gateway + DNS responder) private server, **`armv7` iOS 6.0+ Cydia Substrate tweak (`SFPPrivate`)**, **Android `v119.0.286149` APK patcher & pure-Python v1/v2 signer**, built-in **L2TP/IPSec Home VPN Portal**, and **clean-room DLC asset converter, PVRTC 4bpp repacker & `v119 → v5.26.1` backport pipeline** for **The Sims FreePlay** (Cloudcell Game ID `0036`, DLC manifest `400` on iOS + `v119` on Android).

Tested live on jailbroken **iPad 4 (iOS 8.4.1)**, **iPad 2 (iOS 8.4.1)**, **iPhone 3GS (iOS 6.1.6)**, and **Android**.

> **Clean-room & legal notice:** This repository contains **zero** copyrighted EA / Firemonkeys game binaries, IPA/APK files, textures, models, or DLC asset packs. You must supply your own legitimately obtained game files if you wish to build local DLC packs in `assets/fm-0036/` or patch `data/android/sfp-v119-private.apk`.

---

## Features

- **One-Command LAN Startup (`./start.sh`):** Auto-detects your host LAN IP, auto-generates a local Root CA (`certs/ca.crt`), and runs HTTP `:80`, multi-domain SNI HTTPS `:443`, and a built-in DNS responder `:53` for game domains.
- **Private Server Login & Account Roaming (`GKLocalPlayer` / `GKPlayer` tweak + `/private/*`):**
  - Replaces retired Game Center authentication with private username/password accounts (`G:sfp_<id>`).
  - Unlocks **Cloud Saves** (`SubSync 10508`/`10509`), **Ad-Hoc Gifts** (`SubSync 10480`/`10481`), **Party Boat Neighbor Towns**, and cross-device account roaming.
- **Native Playtime Store (Zero Real Money):**
  - Swizzles `StoreKit` (`SKProductsRequest`, `SKPayment`, `SKMutablePayment`, `SKPaymentQueue`, `NSNumberFormatter`, `NSBundle -appStoreReceiptURL`) and serves all **423 SKUs** priced in **Playtime Points (`PT`)**.
  - Earns `PT` automatically while playing in foreground (`/private/heartbeat`).
  - Verifies purchases server-side via `/drm/api/iphone/verifyAndRecordPurchase` and Cloudcell `SubSync 89` (`STORE_RECEIPT`).
- **In-Game SFP Hub (`SFP · XXX PT` floating button):**
  - Draggable HUD button to check balance/playtime, switch accounts, or redeem Playtime Points for Simoleons / Life Points (LP) / Social Points (SP) via Ad-Hoc Gifts (`/private/redeem-reward`).
- **Party Boat Leaderboards & Friends (`SubSync 10499` `BulkRequest`):**
  - Implements `SFP_UpdateLeaderboardStat_Class`, `SFP_GetFriendsLeaderboard_Class`, and `SFP_LookUpFriendsByGameCenterId_Class` with SQLite-backed town rankings.
- **Android `v119.0.286149` Standalone APK Patcher (`tools/patch_android_apk.py`, `tools/apk_signer.py`, `android-tweak/smali/`):**
  - Redirects Cloudcell, IronMonkey, and EA Nimble HTTP/HTTPS traffic cleanly to your Private Server with trust-all & user CA support (`network_security_config.xml`).
  - Bridges `GooglePlayWorker`, `AndroidAccountManager`, `FacebookWorker`, and `GooglePlay` MTX (`SFPPlaytimeStore`) to native Cloud Save (`SubSync 10508`/`10509` + S3 `/cloudsave/*`), Party Boat friends (`SubSync 10499`), and zero-real-money Playtime Points catalog purchases.
  - Injects a **draggable floating `SFP` HUD pill & Control Panel dialog** and disables third-party and rewarded ads (`GluAdsNativeBridge`, `GluAdsFactory`, `EAAnzu` -> `DummyAdvertising` + ad-host blocker).
  - Packages, aligns (4096-byte page-aligned `.so` entries), and signs with pure-Python APK Signature Scheme v1 + v2.
- **Clean-Room DLC Asset Converter, Native PVRTC 4bpp Encoder & `v119 -> v5.26.1` Backport:**
  - Clean-room `SBIN v4 → v3` downgrader, `TexturePack` (`LZ4_Indexed8` / `PNG`) converter, `ARC0` `.bar` LZMA archive repacker, and a fast C **PVRTC1 4bpp encoder** (`sfp_server/cdn/_pvrtc.c`) outputting native iOS PowerVR SGX `0x7c`/`0x7d` `IM3M3G` textures (4×–8× lower GPU VRAM than uncompressed RGB/RGBA for 256 MB / 512 MB devices).
  - SBIN date-shift (`+10y`), expired unlock-gate & date-lock patcher, `.png -> .tif` UI/profession sprite remapping, and Draper/EA ad killswitch disabler (`sfp_server/cdn/sbin.py`) enabling SimTown Community Market, Hobby/Holiday events, Day Spa, Private Island, Health Club, SimTown Express, and retired House Templates.
  - **Incremental `v119 -> v5.26.1` Content Backport (`sfp_server/cdn/backport.py`, `tools/backport_v119_to_5261.py`):** Backports curated `v119` surfaces, Home Store objects across all 21 categories (`objects.sb` + `objects_economy.sb`), English localization strings (`sims3_deluxe_ios.sb`), `IM4M3G` models, and converted PVRTC4 `.m3g` textures into incremental `manifest_400` delta packs while preserving base packs untouched.
  - `SFPPrivate v1.2.1` automatically unlocks `EnableDLC` once `manifest_400` has been downloaded to disk, keeping first-time device boots crash-free.
- **Web Admin Dashboard (`/admin`), Mobile Setup Page (`/tweak`), and Local VPN Portal (`/vpn`):**
  - Manage accounts, tune Playtime Economy rates, override SKU prices (including `0 PT` / `FREE`), send Ad-Hoc Gifts & HTML Popups (`SubSync 64`), download/clone Cloud Saves, inspect live traffic, and generate one-tap iOS 6 / iOS 8 L2TP/IPSec `.mobileconfig` VPN profiles.

---

## Quick Start

### 1. Install Dependencies (Ubuntu / Debian Linux)

```bash
sudo apt-get update && sudo apt-get install -y python3-venv python3-dev gcc
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Start the Server

```bash
sudo ./start.sh
```

*(Pass an explicit LAN IP if needed: `sudo ./start.sh 192.168.1.100`. To run 24/7 as a systemd service: `sudo ./install_service.sh`.)*

### 3. Set Up Any Jailbroken iOS 6.1.6 / 8.4.1 Device

1. Build `sfp-private.deb` (see below) or download a prebuilt release into `data/tweak/`.
2. In iOS **Settings → Wi-Fi → (i) → DNS**, set DNS to your server's LAN IP (printed on startup).
3. Open Safari on the iPad/iPhone and visit **`http://<SERVER_IP>/tweak`**.
4. Tap **Install iOS Root CA Profile** to trust your server's locally generated HTTPS CA.
5. Tap **Install iOS Tweak (`sfp-private.deb`)** → **Open in Filza** (or **iFile**) → **Install** → respring.
6. Launch **The Sims FreePlay v5.26.1**, tap **`SFP · Sign In`** to create an account, and play!

### 4. Admin Dashboard & Away-From-Home VPN (Native iOS 6 & iOS 8 L2TP/IPSec)

- **Admin Dashboard:** `http://<SERVER_IP>/admin` *(restricted to LAN & VPN clients)*
- **Local VPN Portal:** `http://<SERVER_IP>/vpn` *(restricted to LAN & VPN clients)*

To play away from home without exposing ports `53`, `80`, or `443` publicly:

1. Run the one-time host VPN installer:
   ```bash
   sudo ./vpn/setup_vpn.sh
   ```
2. Forward **only UDP `500` and UDP `4500`** on your router to your server's LAN IP.
3. Open `http://<SERVER_IP>/vpn`, click **Detect My Public IP**, and click **Save & Apply to Host VPN**.
4. Open `http://<SERVER_IP>/vpn` in Safari on your iOS device and tap **All-In-One (VPN + CA)** to install the native VPN profile in one tap.

---

## Building Local DLC Packs (Optional — Bring Your Own Game Files)

If you have extracted your own v5.26.1 IPA (`dist/assets/asset_list_dlc_*.txt`) and local source assets under `assets/data-rip/`:

```bash
# Convert all v5.26.1 DLC models, animations, textures (native PVRTC 4bpp), UI atlases, and audio:
.venv/bin/python tools/convert_dlc_assets.py \
  --source-dir assets/data-rip \
  --asset-lists-dir /path/to/SIMS3_UNIVERSAL.app/dist/assets \
  --output-dir assets/fm-0036

# Optional: append date-shifted live events, Day Spa / Private Island unlocks, and Phase 1/2 v119 backported content:
.venv/bin/python tools/backport_v119_to_5261.py \
  --ipa-root /path/to/SIMS3_UNIVERSAL.app \
  --v119-cache "/path/to/v119/cache" \
  --output-dir assets/fm-0036 \
  --data-push-id 9 --max-surfaces 1500 --max-objects 2000 --phase-prefix p2
```

---

## Patching & Signing the Android `v119` APK (Optional)

```bash
# Requires apktool; produces a v1+v2 signed, page-aligned APK in data/android/:
.venv/bin/python tools/patch_android_apk.py \
  --input-apk /path/to/sims-freeplay-v119.apk \
  --output-apk data/android/sfp-v119-private.apk \
  --server-url http://192.168.1.100
adb install -r data/android/sfp-v119-private.apk
```

---

## Rebuilding the iOS `armv7` Tweak (`SFPPrivate`)

Output goes to `data/tweak/` (`sfp-private.deb`, `SFPPrivate.dylib`, `SFPPrivate.plist`):

```bash
THEOS="$HOME/theos" bash tweak/build.sh
```

Requires a Linux iOS cross-compile toolchain (Theos `clang`, `ldid`, and `iPhoneOS9.3.sdk`). Produces a signed `armv7` (`LC_VERSION_MIN_IPHONEOS 6.0`) `.dylib` and legacy gzip-compressed `.deb` compatible with iOS 6.1.6 and iOS 8.4.1.

---

## Running Tests

```bash
.venv/bin/pytest -v
```

---

## License

MIT License — see [LICENSE](LICENSE).
