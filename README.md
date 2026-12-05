# The Sims FreePlay Private Server (iOS v5.26.1 & Android v119)

A self-hosted private server, custom in-game client Hub, and asset/gameplay customization suite for **The Sims FreePlay**.

Play online with **Cloud Saves**, **Playtime Rewards**, **Free In-App Store**, **Cross-Version Party Boat**, **Server-Wide Weather**, and deep **12-SBIN Gameplay Tweaks** on classic iOS devices and modern Android devices.

---

## Supported Devices & Clients

| Platform | Game Version | How You Connect | Install Package |
| --- | --- | --- | --- |
| **iOS 5.1.1, 6.1.6, 8.4.1** (`armv7`) | `5.26.1` | Modded Standalone IPA (AppSync Unified — no `.deb` needed) | `GET /tweak/sfp-private-5261.ipa` |
| **iOS 5.1.1, 6.1.6, 8.4.1** (`armv7`) | `5.26.1` | Cydia Substrate Tweak (for stock App Store `.ipa`) | `GET /tweak/sfp-private.deb` |
| **Android** (ARM/ARM64) | `119.0.286149` | Patched Signed APK (`sfp-v119-private.apk`) | `GET /tweak/sfp-v119-private.apk` |

---

## 5-Minute Quick Start (For Beginners)

### 1. Install Dependencies & Start the Server

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Generate TLS certificates and start the server on ports 80 & 443
./start.sh
```

> **Tip:** To run automatically in the background on Linux with `systemd`, run:
> `sudo bash install_service.sh`

### 2. Import Stock Game DLC Assets

Place or extract your `5.26.1` DLC packs into `assets/fm-0036/` (or run `tools/import_assets.py`), and keep the 12 stock `.sb` files in `data/base_sbins/` if you plan to customize gameplay rules in **Private Edition Studio**.

### 3. Open the Web Dashboards

Replace `<YOUR_LAN_IP>` with the local IP address of the computer running this server:

- **Admin Dashboard:** `http://<YOUR_LAN_IP>/admin` — Manage players, cloud saves, gifts, crash logs, server-wide weather, and 12-SBIN Private Edition game tweaks.
- **Device Setup Page:** `http://<YOUR_LAN_IP>/tweak` — One-tap downloads for the iOS CA profile, `.deb` tweak, standalone modded `.ipa`, and Android `.apk`.
- **VPN Portal:** `http://<YOUR_LAN_IP>/vpn` — Optional WireGuard profiles so devices connect cleanly without router DNS changes.

### 4. Connect Your Phone or Tablet

- **iOS (Jailbroken `5.1.1` / `6.1.6` / `8.4.1`):**
  1. Open `http://<YOUR_LAN_IP>/tweak` in Safari and install the **iOS CA Certificate** (trust it in Settings).
  2. Install either the **Modded IPA** via Filza/AppSync Unified *(recommended)* **or** install the **Tweak `.deb`** via Cydia/iFile on top of the stock app.
  3. Open the game, tap the floating **SFP** pill, and sign in or create a Private Account.
- **Android (`v119.0.286149`):**
  1. Download and install the **Android APK** from `http://<YOUR_LAN_IP>/tweak`.
  2. Open the game, tap the floating **SFP** pill, enter `http://<YOUR_LAN_IP>` (or route EA domains via DNS/VPN to `<YOUR_LAN_IP>`), tap **Save & Test**, and sign in.

---

## Key Features

| Feature | What It Does | Where It Lives |
| --- | --- | --- |
| **Private Edition Studio (12-SBIN Overhaul)** | Instant 1s actions, Free Build/Upgrades, Free Store + 2M Starter, Infinite Town/XP, No Energy Drain, 1.6x Walk Speed, Unlock All Lots/Quests, Event Booster, plus 4 one-click presets (`Balanced`, `God Mode`, `Hyper Speedrun`, `Clean Vanilla`). | `sfp_server/cdn/game_tweaks.py`, `/admin` -> *Private Edition* tab |
| **Server-Wide World Weather** | Admin sets Sunny, Winter Snow, Christmas Snowfall, Thunderstorm, or Auto + Time-of-Day (`Day`, `Night`, `Day/Night`). Auto-syncs every 30s, on foreground, and on heartbeat across all connected clients (auto-restores local Day/Night when turned off). | `/admin/weather`, `/private/world`, `/admin` -> *Private Edition* tab |
| **Cross-Version Party Boat** | Allows iOS `v5.26.1` and Android `v119` players to visit each other's neighbor towns without "No Town" errors (`Party Boat Cross-Play OK`). | `sfp_server/cloudcell/save_compat.py` |
| **Playtime Points & Free Store** | Earn passive Playtime Points (`+10 PT/min` default) while playing, redeem Simoleons/LP/SP/Mega Pack/Builder Vault bundles in the SFP Hub, and claim StoreKit / Google Play packs for free. | `sfp_server/private/` |
| **In-Game SFP Hub (`v1.7.2` iOS / `v119` Android)** | Floating draggable status pill with account login, Playtime redemptions, read-only World Weather display, `Reset Pill Pos`, plus iOS `60 FPS`, live `Perf Graph` overlay (FPS/ms/RAM waveform), `VRAM Saver`, and `Fix Stuck Update`. | `tweak/SFPPrivate.m`, `android-tweak/smali/` |
| **Auto Crash Reporting** | Automatically uploads iOS signal/`.ips` logs and Android Java exceptions to `/private/crash-report` for instant inspection in `/admin`. | `tweak/SFPPrivate.m`, `android-tweak/.../SFPCrashReporter.smali` |

---

## Repository Map

```text
sims-freeplay-5261-server/
├── run.py                  # Main launcher (ports 80 HTTP + 443 TLS)
├── start.sh                # Convenience startup wrapper
├── install_service.sh      # Installs sfp-server systemd unit on Linux
├── sfp_server/             # FastAPI backend server package
│   ├── app.py              # ASGI app wiring, domain routing & middleware
│   ├── config.py           # ServerSettings, GAME_DOMAINS, env/path config
│   ├── storage.py          # SQLite persistence (accounts, saves, gifts, KV)
│   ├── admin/              # Admin REST API (/admin/*) and ES5 UI dashboard
│   ├── cdn/                # DataPush manifests, SBIN patcher, M3G/PVRTC tools
│   ├── cloudcell/          # SubSync cloud saves + cross-version Party Boat
│   ├── private/            # Auth, heartbeat, Playtime store, weather, crash API
│   ├── proxy/              # Local DNS responder & HTTP/HTTPS traffic gateway
│   ├── synergy/            # EA Synergy auth, entitlements, & time endpoints
│   ├── tls/                # Local Root CA & per-domain certificate generator
│   └── vpn/                # WireGuard VPN portal (/vpn) & local access guard
├── tweak/                  # iOS v5.26.1 Substrate tweak & build script (MRC, iOS 5.1+)
├── android-tweak/smali/    # Android v119 injected smali client + crash reporter
├── tools/                  # CLI tools for building IPA/APK, backporting & tweaks
├── tests/                  # Pytest unit & integration test suite
└── docs/                   # Deeper technical notes (ARCHITECTURE.md)
```

---

## Common Developer & Builder Commands

```bash
# Run the full test suite
.venv/bin/pytest -q

# Rebuild iOS Cydia Substrate .dylib & .deb (SFPPrivate v1.7.2, iOS 5.1+)
bash tweak/build.sh

# Build standalone jailbroken Modded IPA from stock v5.26.1 .ipa
.venv/bin/python tools/build_modded_ipa.py --ipa /path/to/FreePlay-v5.26.1.ipa

# Rebuild & sign Android v119 Private Edition APK
.venv/bin/python tools/patch_android_apk.py \
  --input-apk /path/to/FreePlay-v119.apk \
  --output-apk data/android/sfp-v119-private.apk \
  --server-url http://cdn.skum.eamobile.com

# Apply or reset 12-SBIN Private Edition tweaks from CLI
.venv/bin/python tools/apply_game_tweaks.py --help
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for how the server, 12-SBIN DataPush pipeline, Cross-Version Party Boat, and native iOS/Android hooks work under the hood.
