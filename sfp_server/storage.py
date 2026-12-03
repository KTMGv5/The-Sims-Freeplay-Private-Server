"""SQLite persistence for Synergy IDs, Cloudcell members, and captured traffic."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


def extract_playtime_receipt_token(raw: str) -> str | None:
    """Extract a ``sfp-pt-<hex>`` Playtime Store receipt token from any iOS encoding.

    Handles:
    - Plain UTF-8 token (``sfp-pt-...``)
    - iOS 6 ``[NSData description]`` hex format (``<7366702d 70742d...>``) and raw hex
    - Base64-encoded receipt data (iOS 7+/8 ``[NSBundle appStoreReceiptURL]``)
    """
    text = (raw or "").strip()
    if not text:
        return None

    m = re.search(r"sfp-pt-[0-9a-fA-F]+", text)
    if m:
        return m.group(0)

    # iOS 6 Nimble fallback formats `[SKPaymentTransaction transactionReceipt]` via
    # `[NSData description]` -> "<7366702d 70742d39 ...>"
    hex_clean = re.sub(r"[\s<>]", "", text)
    if len(hex_clean) >= 14 and len(hex_clean) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", hex_clean):
        try:
            decoded_hex = bytes.fromhex(hex_clean).decode("utf-8", errors="ignore")
            m = re.search(r"sfp-pt-[0-9a-fA-F]+", decoded_hex)
            if m:
                return m.group(0)
        except ValueError:
            pass

    # Base64-encoded receipt payload (iOS 7+/8)
    try:
        dec_b64 = base64.b64decode(text, validate=False).decode("utf-8", errors="ignore")
        m = re.search(r"sfp-pt-[0-9a-fA-F]+", dec_b64)
        if m:
            return m.group(0)
    except Exception:
        pass

    return None


class ServerStorage:
    """Thread-safe lightweight SQLite store."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS synergy_devices (
                    device_key TEXT PRIMARY KEY,
                    ea_device_id TEXT NOT NULL,
                    ea_hardware_id TEXT NOT NULL,
                    anon_uid TEXT NOT NULL,
                    anon_user_token TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    last_seen REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS cloudcell_members (
                    member_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_key TEXT UNIQUE NOT NULL,
                    device_info TEXT,
                    display_name TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    last_seen REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS adhoc_gifts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member_id INTEGER NOT NULL,
                    gift_type INTEGER NOT NULL DEFAULT 1,
                    reward_spec TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL,
                    delivered_at REAL,
                    claimed_at REAL
                );

                CREATE TABLE IF NOT EXISTS in_game_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member_id INTEGER,
                    title TEXT NOT NULL DEFAULT '',
                    msg_token TEXT NOT NULL DEFAULT '',
                    html_body TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL,
                    delivered_at REAL
                );

                CREATE TABLE IF NOT EXISTS cloud_saves (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member_id INTEGER NOT NULL,
                    slot_key TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    md5_hex TEXT NOT NULL,
                    device_name TEXT NOT NULL DEFAULT '',
                    uploaded_header TEXT NOT NULL DEFAULT '',
                    savegame_version TEXT NOT NULL DEFAULT '',
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    updated_at REAL NOT NULL,
                    UNIQUE(member_id, slot_key)
                );

                CREATE TABLE IF NOT EXISTS private_accounts (
                    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    username_lower TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL DEFAULT '',
                    password_salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    auth_token TEXT UNIQUE NOT NULL,
                    member_id INTEGER,
                    playtime_seconds INTEGER NOT NULL DEFAULT 0,
                    playtime_points INTEGER NOT NULL DEFAULT 250,
                    last_heartbeat_at REAL,
                    created_at REAL NOT NULL,
                    last_login_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS store_purchases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER,
                    member_id INTEGER,
                    product_id TEXT NOT NULL,
                    item_title TEXT NOT NULL DEFAULT '',
                    points_cost INTEGER NOT NULL DEFAULT 0,
                    receipt_token TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'purchased',
                    created_at REAL NOT NULL,
                    verified_at REAL
                );

                CREATE TABLE IF NOT EXISTS store_price_overrides (
                    product_id TEXT PRIMARY KEY,
                    points_cost INTEGER NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS traffic_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    method TEXT NOT NULL,
                    host TEXT NOT NULL,
                    path TEXT NOT NULL,
                    query TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    req_size INTEGER NOT NULL,
                    resp_size INTEGER NOT NULL,
                    note TEXT,
                    req_hex TEXT
                );

                CREATE TABLE IF NOT EXISTS leaderboard_stats (
                    member_id INTEGER PRIMARY KEY,
                    stat1 INTEGER NOT NULL DEFAULT 0,
                    stat2 INTEGER NOT NULL DEFAULT 0,
                    stat3 INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS server_kv (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            # Safe migrations for pre-existing databases
            existing_cols = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(cloudcell_members)").fetchall()
            }
            if "display_name" not in existing_cols:
                self._conn.execute(
                    "ALTER TABLE cloudcell_members ADD COLUMN display_name TEXT DEFAULT ''"
                )
            if "notes" not in existing_cols:
                self._conn.execute(
                    "ALTER TABLE cloudcell_members ADD COLUMN notes TEXT DEFAULT ''"
                )
            # Remove any bogus sentinel / overflow (>= 2^31-1) member IDs and repair private_accounts links
            self._conn.execute("DELETE FROM cloudcell_members WHERE member_id >= 2147483647")
            broken_accts = self._conn.execute(
                "SELECT account_id, username, display_name FROM private_accounts WHERE member_id IS NULL OR member_id >= 2147483647"
            ).fetchall()
            if broken_accts:
                now = time.time()
                for ba in broken_accts:
                    # Prefer adopting an existing valid unlinked member (e.g. #100001 with existing saves)
                    unlinked = self._conn.execute(
                        """
                        SELECT m.member_id FROM cloudcell_members m
                        WHERE m.member_id > 0 AND m.member_id < 2147483647
                          AND NOT EXISTS (
                              SELECT 1 FROM private_accounts p WHERE p.member_id = m.member_id
                          )
                        ORDER BY m.member_id ASC LIMIT 1
                        """
                    ).fetchone()
                    if unlinked is not None:
                        fixed_mid = int(unlinked["member_id"])
                    else:
                        cur_mx = self._conn.execute(
                            "SELECT COALESCE(MAX(member_id), 100000) FROM cloudcell_members WHERE member_id < 2147483647"
                        )
                        fixed_mid = max(100001, int(cur_mx.fetchone()[0] or 100000) + 1)
                        self._conn.execute(
                            """
                            INSERT INTO cloudcell_members
                                (member_id, client_key, device_info, display_name, notes, created_at, last_seen)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                fixed_mid,
                                f"private_account:{ba['username'].lower()}",
                                f"private_account|{ba['username']}",
                                ba["display_name"] or ba["username"],
                                "Linked to Private Server Account",
                                now,
                                now,
                            ),
                        )
                    self._conn.execute(
                        "UPDATE private_accounts SET member_id = ? WHERE account_id = ?",
                        (fixed_mid, int(ba["account_id"])),
                    )
                    self._conn.execute(
                        "UPDATE cloudcell_members SET display_name = ? WHERE member_id = ? AND (display_name IS NULL OR display_name = '')",
                        (ba["display_name"] or ba["username"], fixed_mid),
                    )
            cur = self._conn.execute(
                "SELECT COALESCE(MAX(member_id), 100000) FROM cloudcell_members WHERE member_id < 2147483647"
            )
            max_id = int(cur.fetchone()[0] or 100000)
            self._conn.execute("DELETE FROM sqlite_sequence WHERE name = 'cloudcell_members'")
            self._conn.execute(
                "INSERT INTO sqlite_sequence(name, seq) VALUES ('cloudcell_members', ?)",
                (max(100000, max_id),),
            )
            acct_cur = self._conn.execute(
                "SELECT COALESCE(MAX(account_id), 200000) FROM private_accounts"
            )
            max_acct = int(acct_cur.fetchone()[0] or 200000)
            self._conn.execute("DELETE FROM sqlite_sequence WHERE name = 'private_accounts'")
            self._conn.execute(
                "INSERT INTO sqlite_sequence(name, seq) VALUES ('private_accounts', ?)",
                (max(200000, max_acct),),
            )
            # Mark direct Playtime reward redemptions as verified so history badges stay green
            self._conn.execute(
                """
                UPDATE store_purchases
                SET status = 'verified', verified_at = COALESCE(verified_at, created_at)
                WHERE product_id LIKE 'sfp.reward.%' AND status = 'purchased'
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Synergy identity management
    # ------------------------------------------------------------------
    def get_or_create_synergy_device(
        self,
        device_key: str,
        preferred_device_id: str | None = None,
        preferred_uid: str | None = None,
        preferred_hw_id: str | None = None,
    ) -> dict[str, str]:
        now = time.time()
        norm_key = (device_key or "default-ios-device").strip()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM synergy_devices WHERE device_key = ?", (norm_key,)
            ).fetchone()
            if row is not None:
                self._conn.execute(
                    "UPDATE synergy_devices SET last_seen = ? WHERE device_key = ?",
                    (now, norm_key),
                )
                self._conn.commit()
                return {
                    "device_key": row["device_key"],
                    "ea_device_id": row["ea_device_id"],
                    "ea_hardware_id": row["ea_hardware_id"],
                    "anon_uid": row["anon_uid"],
                    "anon_user_token": row["anon_user_token"],
                }

            ea_device_id = preferred_device_id or f"sfp-{secrets.token_hex(12)}"
            # Nimble calls [hwId stringValue] and [uid stringValue], so both must be numeric IDs
            clean_hw = (preferred_hw_id or "").strip()
            ea_hardware_id = (
                clean_hw if clean_hw.isdigit() else str(100_000_000 + secrets.randbelow(899_999_999))
            )
            anon_uid = preferred_uid or str(10_000_000_000 + secrets.randbelow(89_999_999_999))
            anon_user_token = f"sfptok_{secrets.token_hex(16)}"
            self._conn.execute(
                """
                INSERT INTO synergy_devices
                    (device_key, ea_device_id, ea_hardware_id, anon_uid, anon_user_token, created_at, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (norm_key, ea_device_id, ea_hardware_id, anon_uid, anon_user_token, now, now),
            )
            self._conn.commit()
            return {
                "device_key": norm_key,
                "ea_device_id": ea_device_id,
                "ea_hardware_id": ea_hardware_id,
                "anon_uid": anon_uid,
                "anon_user_token": anon_user_token,
            }

    def find_synergy_device_by_id(self, ea_device_id: str) -> dict[str, str] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM synergy_devices WHERE ea_device_id = ?", (ea_device_id,)
            ).fetchone()
            if row is None:
                return None
            return {
                "device_key": row["device_key"],
                "ea_device_id": row["ea_device_id"],
                "ea_hardware_id": row["ea_hardware_id"],
                "anon_uid": row["anon_uid"],
                "anon_user_token": row["anon_user_token"],
            }

    def find_synergy_device_by_hw_id(self, ea_hardware_id: str) -> dict[str, str] | None:
        clean_hw = (ea_hardware_id or "").strip()
        if not clean_hw:
            return None
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM synergy_devices WHERE ea_hardware_id = ? ORDER BY last_seen DESC LIMIT 1",
                (clean_hw,),
            ).fetchone()
            if row is None:
                return None
            self._conn.execute(
                "UPDATE synergy_devices SET last_seen = ? WHERE device_key = ?",
                (now, row["device_key"]),
            )
            self._conn.commit()
            return {
                "device_key": row["device_key"],
                "ea_device_id": row["ea_device_id"],
                "ea_hardware_id": row["ea_hardware_id"],
                "anon_uid": row["anon_uid"],
                "anon_user_token": row["anon_user_token"],
            }

    # ------------------------------------------------------------------
    # Cloudcell member management
    # ------------------------------------------------------------------
    def get_or_create_member_id(
        self,
        requested_member_id: int,
        client_key: str,
        device_info: str = "",
        default_member_id: int = 100001,
    ) -> int:
        now = time.time()
        # Cloudcell sends 0 or 0xFFFFFFFF (-1) when no member_id has been assigned yet
        valid_requested = 0 < requested_member_id < 0x7FFFFFFF
        with self._lock:
            if valid_requested:
                row = self._conn.execute(
                    "SELECT member_id FROM cloudcell_members WHERE member_id = ?",
                    (requested_member_id,),
                ).fetchone()
                if row is not None:
                    self._conn.execute(
                        "UPDATE cloudcell_members SET last_seen = ?, device_info = ? WHERE member_id = ?",
                        (now, device_info, requested_member_id),
                    )
                    self._conn.commit()
                    return int(row["member_id"])
                # Honor existing client-supplied member_id if not yet registered
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO cloudcell_members
                        (member_id, client_key, device_info, created_at, last_seen)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (requested_member_id, f"mid:{requested_member_id}:{client_key}", device_info, now, now),
                )
                self._conn.commit()
                return requested_member_id

            norm_key = client_key.strip() or f"anon:{secrets.token_hex(8)}"
            row = self._conn.execute(
                "SELECT member_id FROM cloudcell_members WHERE client_key = ?", (norm_key,)
            ).fetchone()
            if row is None and device_info.strip():
                # Also match by device_info (preferring rows already linked to a Private Account
                # whose client_key was updated to "private_account:<username>") so devices that
                # lose their local Cloudcell ID cache never spawn duplicate member_id rows.
                row = self._conn.execute(
                    """
                    SELECT member_id FROM cloudcell_members
                    WHERE device_info = ?
                    ORDER BY CASE WHEN client_key LIKE 'private_account:%' THEN 0 ELSE 1 END,
                             member_id ASC
                    LIMIT 1
                    """,
                    (device_info.strip(),),
                ).fetchone()
            if row is not None:
                self._conn.execute(
                    "UPDATE cloudcell_members SET last_seen = ?, device_info = ? WHERE member_id = ?",
                    (now, device_info, row["member_id"]),
                )
                self._conn.commit()
                return int(row["member_id"])

            cur = self._conn.execute(
                "SELECT COALESCE(MAX(member_id), ?) FROM cloudcell_members WHERE member_id < 2147483647",
                (default_member_id - 1,),
            )
            next_id = max(default_member_id, int(cur.fetchone()[0]) + 1)
            self._conn.execute(
                """
                INSERT INTO cloudcell_members (member_id, client_key, device_info, created_at, last_seen)
                VALUES (?, ?, ?, ?, ?)
                """,
                (next_id, norm_key, device_info, now, now),
            )
            self._conn.commit()
            return next_id

    def bind_client_key_to_member(self, client_key: str, member_id: int) -> None:
        """Bind `client_key` and `device_info` to `member_id` so subsequent anon boots stay linked."""
        norm_key = (client_key or "").strip()
        if not norm_key or member_id <= 0 or member_id >= 0x7FFFFFFF:
            return
        now = time.time()
        dev_info = norm_key[:256]
        with self._lock:
            conflict = self._conn.execute(
                "SELECT member_id FROM cloudcell_members WHERE client_key = ?",
                (norm_key,),
            ).fetchone()
            if conflict is not None and int(conflict["member_id"]) != member_id:
                old_mid = int(conflict["member_id"])
                self._conn.execute(
                    "UPDATE cloudcell_members SET client_key = ? WHERE member_id = ?",
                    (f"reassigned:{old_mid}:{norm_key}", old_mid),
                )
            existing = self._conn.execute(
                "SELECT member_id FROM cloudcell_members WHERE member_id = ?",
                (member_id,),
            ).fetchone()
            if existing is not None:
                self._conn.execute(
                    """
                    UPDATE cloudcell_members
                    SET client_key = ?, device_info = ?, last_seen = ?
                    WHERE member_id = ?
                    """,
                    (norm_key, dev_info, now, member_id),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO cloudcell_members (member_id, client_key, device_info, created_at, last_seen)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (member_id, norm_key, dev_info, now, now),
                )
            self._conn.commit()

    def award_cloud_save_bonus(
        self,
        member_id: int,
        *,
        bonus_points: int = 25,
        cooldown_sec: int = 3600,
    ) -> dict[str, Any] | None:
        """Award Playtime Points when uploading a Cloud Save (rate-limited by cooldown_sec)."""
        if member_id <= 0 or member_id >= 0x7FFFFFFF:
            return None
        now = time.time()
        with self._lock:
            acct = self._conn.execute(
                "SELECT account_id, username, playtime_points FROM private_accounts WHERE member_id = ?",
                (member_id,),
            ).fetchone()
            if acct is None:
                return None
            account_id = int(acct["account_id"])
            current_pts = int(acct["playtime_points"])
            kv_key = f"cloudsave_bonus_ts:{account_id}"
            kv_row = self._conn.execute(
                "SELECT value FROM server_kv WHERE key = ?",
                (kv_key,),
            ).fetchone()
            if kv_row is not None and cooldown_sec > 0:
                try:
                    last_ts = float(kv_row["value"])
                    if now - last_ts < cooldown_sec:
                        return {
                            "awarded": False,
                            "points": 0,
                            "balance": current_pts,
                            "username": acct["username"],
                        }
                except ValueError:
                    pass
            new_balance = current_pts + max(0, int(bonus_points))
            self._conn.execute(
                "UPDATE private_accounts SET playtime_points = ? WHERE account_id = ?",
                (new_balance, account_id),
            )
            self._conn.execute(
                """
                INSERT INTO server_kv (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (kv_key, str(now)),
            )
            self._conn.commit()
            return {
                "awarded": True,
                "points": max(0, int(bonus_points)),
                "balance": new_balance,
                "username": acct["username"],
            }

    def list_members(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT m.*,
                       (SELECT COUNT(*) FROM adhoc_gifts g WHERE g.member_id = m.member_id AND g.status = 'pending') AS pending_gifts,
                       (SELECT COUNT(*) FROM adhoc_gifts g WHERE g.member_id = m.member_id) AS total_gifts,
                       (SELECT COUNT(*) FROM cloud_saves s WHERE s.member_id = m.member_id) AS save_count
                FROM cloudcell_members m
                ORDER BY m.last_seen DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_member(self, member_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cloudcell_members WHERE member_id = ?", (member_id,)
            ).fetchone()
            return dict(row) if row is not None else None

    def update_member(
        self, member_id: int, *, display_name: str | None = None, notes: str | None = None
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cloudcell_members WHERE member_id = ?", (member_id,)
            ).fetchone()
            if row is None:
                return None
            new_name = row["display_name"] if display_name is None else display_name.strip()
            new_notes = row["notes"] if notes is None else notes.strip()
            self._conn.execute(
                "UPDATE cloudcell_members SET display_name = ?, notes = ? WHERE member_id = ?",
                (new_name, new_notes, member_id),
            )
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM cloudcell_members WHERE member_id = ?", (member_id,)
            ).fetchone()
            return dict(updated) if updated is not None else None

    def delete_member(self, member_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM cloudcell_members WHERE member_id = ?", (member_id,)
            )
            self._conn.execute("DELETE FROM adhoc_gifts WHERE member_id = ?", (member_id,))
            self._conn.execute("DELETE FROM in_game_messages WHERE member_id = ?", (member_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list_synergy_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM synergy_devices ORDER BY last_seen DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_synergy_device(self, device_key: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM synergy_devices WHERE device_key = ?", (device_key,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Ad-Hoc Gifts (SubSync 10480 FetchAdHocGifts / 10481 AckAdHocGifts)
    # ------------------------------------------------------------------
    def create_adhoc_gift(
        self,
        *,
        member_id: int,
        reward_spec: str,
        title: str = "Private Server Gift",
        message: str = "Enjoy your rewards!",
        gift_type: int = 1,
    ) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO adhoc_gifts
                    (member_id, gift_type, reward_spec, title, message, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
                """,
                (member_id, gift_type, reward_spec.strip(), title.strip(), message.strip(), now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM adhoc_gifts WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    def fetch_and_mark_pending_gifts(
        self,
        member_id: int,
        *,
        gift_type: int | None = None,
    ) -> list[dict[str, Any]]:
        """Atomically fetch pending Ad-Hoc gifts for `member_id` and mark them delivered.

        When `gift_type` is positive (e.g. v119 Offerwall filter `u32(2)`), only
        matching `gift_type` rows are claimed so Offerwall polls do not consume
        `gift_type=1` Playtime rewards before the general `u32(0)` fetch arrives.
        """
        now = time.time()
        with self._lock:
            if gift_type is not None and gift_type > 0:
                rows = self._conn.execute(
                    "SELECT * FROM adhoc_gifts WHERE member_id = ? AND status = 'pending' AND gift_type = ? ORDER BY id ASC",
                    (member_id, gift_type),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM adhoc_gifts WHERE member_id = ? AND status = 'pending' ORDER BY id ASC",
                    (member_id,),
                ).fetchall()
            if rows:
                ids = [int(r["id"]) for r in rows]
                placeholders = ",".join("?" for _ in ids)
                self._conn.execute(
                    f"UPDATE adhoc_gifts SET status = 'delivered', delivered_at = ? WHERE id IN ({placeholders})",
                    [now, *ids],
                )
                self._conn.commit()
            return [dict(r) for r in rows]

    def acknowledge_adhoc_gifts(self, member_id: int, gift_ids: list[int]) -> int:
        if not gift_ids:
            return 0
        now = time.time()
        with self._lock:
            placeholders = ",".join("?" for _ in gift_ids)
            cur = self._conn.execute(
                f"UPDATE adhoc_gifts SET status = 'claimed', claimed_at = ? "
                f"WHERE member_id = ? AND id IN ({placeholders})",
                [now, member_id, *gift_ids],
            )
            self._conn.commit()
            return cur.rowcount

    def list_adhoc_gifts(self, member_id: int | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            if member_id is not None:
                rows = self._conn.execute(
                    "SELECT * FROM adhoc_gifts WHERE member_id = ? ORDER BY id DESC LIMIT ?",
                    (member_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM adhoc_gifts ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
            return [dict(r) for r in rows]

    def requeue_adhoc_gift(self, gift_id: int) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE adhoc_gifts SET status = 'pending', delivered_at = NULL, claimed_at = NULL WHERE id = ?",
                (gift_id,),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            row = self._conn.execute("SELECT * FROM adhoc_gifts WHERE id = ?", (gift_id,)).fetchone()
            return dict(row) if row else None

    def delete_adhoc_gift(self, gift_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM adhoc_gifts WHERE id = ?", (gift_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # In-Game HTML Announcements (SubSync 10641)
    # ------------------------------------------------------------------
    def create_in_game_message(
        self,
        *,
        html_body: str,
        title: str = "Server Notice",
        member_id: int | None = None,
        msg_token: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        token = msg_token.strip() or f"msg-{int(now)}-{secrets.token_hex(3)}"
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO in_game_messages
                    (member_id, title, msg_token, html_body, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (member_id, title.strip(), token, html_body, now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM in_game_messages WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    def pop_pending_in_game_message(self, member_id: int) -> dict[str, Any] | None:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM in_game_messages
                WHERE status = 'pending' AND (member_id = ? OR member_id IS NULL)
                ORDER BY CASE WHEN member_id = ? THEN 0 ELSE 1 END, id ASC
                LIMIT 1
                """,
                (member_id, member_id),
            ).fetchone()
            if row is None:
                return None
            self._conn.execute(
                "UPDATE in_game_messages SET status = 'delivered', delivered_at = ? WHERE id = ?",
                (now, row["id"]),
            )
            self._conn.commit()
            return dict(row)

    def list_in_game_messages(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM in_game_messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_in_game_message(self, msg_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM in_game_messages WHERE id = ?", (msg_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Cloud Saves (SubSync 10508 GetDownloadUrls / 10509 GetUploadUrl)
    # ------------------------------------------------------------------
    def upsert_cloud_save(
        self,
        *,
        member_id: int,
        slot_key: str,
        file_path: str,
        size_bytes: int,
        md5_hex: str,
        device_name: str = "",
        uploaded_header: str = "",
        savegame_version: str = "",
        extra_meta: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        now = time.time()
        meta_json = json.dumps(extra_meta or {}, sort_keys=True)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO cloud_saves
                    (member_id, slot_key, file_path, size_bytes, md5_hex,
                     device_name, uploaded_header, savegame_version, meta_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(member_id, slot_key) DO UPDATE SET
                    file_path = excluded.file_path,
                    size_bytes = excluded.size_bytes,
                    md5_hex = excluded.md5_hex,
                    device_name = excluded.device_name,
                    uploaded_header = excluded.uploaded_header,
                    savegame_version = excluded.savegame_version,
                    meta_json = excluded.meta_json,
                    updated_at = excluded.updated_at
                """,
                (
                    member_id,
                    slot_key,
                    file_path,
                    size_bytes,
                    md5_hex,
                    device_name,
                    uploaded_header,
                    savegame_version,
                    meta_json,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM cloud_saves WHERE member_id = ? AND slot_key = ?",
                (member_id, slot_key),
            ).fetchone()
            return dict(row)

    def get_cloud_save(self, member_id: int, slot_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cloud_saves WHERE member_id = ? AND slot_key = ?",
                (member_id, slot_key),
            ).fetchone()
            return dict(row) if row is not None else None

    def get_cloud_save_by_id(self, save_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cloud_saves WHERE id = ?", (save_id,)
            ).fetchone()
            return dict(row) if row is not None else None

    def list_cloud_saves(
        self,
        member_id: int | None = None,
        slot_key: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if member_id is not None and slot_key is not None:
                rows = self._conn.execute(
                    "SELECT * FROM cloud_saves WHERE member_id = ? AND slot_key = ? ORDER BY updated_at DESC",
                    (member_id, slot_key),
                ).fetchall()
            elif member_id is not None:
                rows = self._conn.execute(
                    "SELECT * FROM cloud_saves WHERE member_id = ? ORDER BY updated_at DESC",
                    (member_id,),
                ).fetchall()
            elif slot_key is not None:
                rows = self._conn.execute(
                    "SELECT * FROM cloud_saves WHERE slot_key = ? ORDER BY updated_at DESC",
                    (slot_key,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM cloud_saves ORDER BY updated_at DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def delete_cloud_save(self, save_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cloud_saves WHERE id = ?", (save_id,)
            ).fetchone()
            if row is None:
                return None
            self._conn.execute("DELETE FROM cloud_saves WHERE id = ?", (save_id,))
            self._conn.commit()
            return dict(row)

    # ------------------------------------------------------------------
    # Private Server Accounts, Playtime Points & Playtime Store
    # ------------------------------------------------------------------
    @staticmethod
    def _hash_password(password: str, salt_hex: str) -> str:
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            100_000,
        )
        return dk.hex()

    @staticmethod
    def _public_account(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d.pop("password_salt", None)
        d.pop("password_hash", None)
        d["gc_player_id"] = f"G:sfp_{d['account_id']}"
        return d

    def register_private_account(
        self,
        *,
        username: str,
        password: str,
        display_name: str = "",
        starter_points: int = 250,
        member_id: int | None = None,
    ) -> dict[str, Any]:
        clean_user = username.strip()
        if len(clean_user) < 2 or len(clean_user) > 32:
            raise ValueError("Username must be 2-32 characters.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")
        user_lower = clean_user.lower()
        disp = (display_name or clean_user).strip()[:40] or clean_user
        salt = secrets.token_hex(16)
        pw_hash = self._hash_password(password, salt)
        token = f"sfpa_{secrets.token_hex(24)}"
        now = time.time()

        with self._lock:
            exists = self._conn.execute(
                "SELECT account_id FROM private_accounts WHERE username_lower = ?",
                (user_lower,),
            ).fetchone()
            if exists is not None:
                raise ValueError(f"Username '{clean_user}' is already taken.")

            # Ensure a dedicated 32-bit Cloudcell member_id exists for this account if not supplied
            linked_mid = member_id if (member_id is not None and 0 < member_id < 2147483647) else None
            if linked_mid is None:
                cur_mx = self._conn.execute(
                    "SELECT COALESCE(MAX(member_id), 100000) FROM cloudcell_members WHERE member_id < 2147483647"
                )
                linked_mid = max(100001, int(cur_mx.fetchone()[0] or 100000) + 1)
                self._conn.execute(
                    """
                    INSERT INTO cloudcell_members
                        (member_id, client_key, device_info, display_name, notes, created_at, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        linked_mid,
                        f"private_account:{user_lower}",
                        f"private_account|{clean_user}",
                        disp,
                        "Linked to Private Server Account",
                        now,
                        now,
                    ),
                )

            cur = self._conn.execute(
                """
                INSERT INTO private_accounts (
                    username, username_lower, display_name,
                    password_salt, password_hash, auth_token,
                    member_id, playtime_seconds, playtime_points,
                    last_heartbeat_at, created_at, last_login_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, NULL, ?, ?)
                """,
                (
                    clean_user,
                    user_lower,
                    disp,
                    salt,
                    pw_hash,
                    token,
                    linked_mid,
                    max(0, int(starter_points)),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?",
                (int(cur.lastrowid),),
            ).fetchone()
            return self._public_account(row)

    def authenticate_private_account(
        self, *, username: str, password: str
    ) -> dict[str, Any] | None:
        user_lower = username.strip().lower()
        if not user_lower or not password:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE username_lower = ?",
                (user_lower,),
            ).fetchone()
            if row is None:
                return None
            expected = row["password_hash"]
            actual = self._hash_password(password, row["password_salt"])
            if not hmac.compare_digest(expected, actual):
                return None
            now = time.time()
            self._conn.execute(
                "UPDATE private_accounts SET last_login_at = ? WHERE account_id = ?",
                (now, int(row["account_id"])),
            )
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?",
                (int(row["account_id"]),),
            ).fetchone()
            return self._public_account(updated)

    def get_private_account_by_token(self, token: str) -> dict[str, Any] | None:
        clean = (token or "").strip()
        if not clean:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE auth_token = ?", (clean,)
            ).fetchone()
            return self._public_account(row) if row is not None else None

    def get_private_account_by_id(self, account_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            return self._public_account(row) if row is not None else None

    def get_private_account_by_gc_id(self, gc_player_id: str) -> dict[str, Any] | None:
        clean = (gc_player_id or "").strip()
        if clean.startswith("G:sfp_"):
            suffix = clean[6:]
        elif clean.startswith("sfp_"):
            suffix = clean[4:]
        else:
            return None
        if not suffix.isdigit():
            return None
        return self.get_private_account_by_id(int(suffix))

    def link_private_account_member(self, account_id: int, member_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE private_accounts SET member_id = ? WHERE account_id = ?",
                (member_id, account_id),
            )
            self._conn.commit()

    def list_private_accounts(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM private_accounts ORDER BY account_id ASC"
            ).fetchall()
            return [self._public_account(r) for r in rows]

    def list_private_friends(self, exclude_account_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT account_id, username, display_name, member_id, playtime_seconds, playtime_points
                FROM private_accounts
                WHERE account_id != ?
                ORDER BY account_id ASC
                """,
                (exclude_account_id,),
            ).fetchall()
            return [
                {
                    "account_id": int(r["account_id"]),
                    "gc_player_id": f"G:sfp_{r['account_id']}",
                    "username": r["username"],
                    "display_name": r["display_name"] or r["username"],
                    "member_id": r["member_id"],
                }
                for r in rows
            ]

    def update_private_account(
        self,
        account_id: int,
        *,
        display_name: str | None = None,
        playtime_points: int | None = None,
        delta_points: int | None = None,
        new_password: str | None = None,
        member_id: int | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            if row is None:
                return None
            new_disp = row["display_name"] if display_name is None else display_name.strip()[:40]
            new_pts = int(row["playtime_points"])
            if playtime_points is not None:
                new_pts = max(0, int(playtime_points))
            elif delta_points is not None:
                new_pts = max(0, new_pts + int(delta_points))
            new_mid = row["member_id"] if member_id is None else int(member_id)
            salt = row["password_salt"]
            pw_hash = row["password_hash"]
            if new_password is not None and len(new_password) >= 4:
                salt = secrets.token_hex(16)
                pw_hash = self._hash_password(new_password, salt)
            self._conn.execute(
                """
                UPDATE private_accounts
                SET display_name = ?, playtime_points = ?, member_id = ?,
                    password_salt = ?, password_hash = ?
                WHERE account_id = ?
                """,
                (new_disp, new_pts, new_mid, salt, pw_hash, account_id),
            )
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            return self._public_account(updated)

    def delete_private_account(self, account_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM private_accounts WHERE account_id = ?", (account_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def record_playtime_heartbeat(
        self,
        account_id: int,
        *,
        elapsed_seconds: int = 60,
        points_per_minute: int = 10,
    ) -> dict[str, Any] | None:
        """Credit active playtime and earn Playtime Points (clamped safely against abuse/sleep)."""
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            if row is None:
                return None
            last_hb = row["last_heartbeat_at"]
            # Cap credited delta cleanly: 5..120s per heartbeat, and prevent rapid double-ticking
            if last_hb is not None:
                wall_delta = max(0.0, now - float(last_hb))
                if wall_delta < 5.0:
                    return {
                        **self._public_account(row),
                        "earned_seconds": 0,
                        "earned_points": 0,
                    }
                credited_sec = int(min(max(1, elapsed_seconds), wall_delta + 5.0, 120.0))
            else:
                credited_sec = int(min(max(1, elapsed_seconds), 60))

            old_total = int(row["playtime_seconds"])
            new_total = old_total + credited_sec
            # Award fractional minutes accurately using integer bucket boundaries
            old_pts_earned = (old_total * max(0, int(points_per_minute))) // 60
            new_pts_earned = (new_total * max(0, int(points_per_minute))) // 60
            earned_pts = max(0, new_pts_earned - old_pts_earned)
            new_balance = int(row["playtime_points"]) + earned_pts

            self._conn.execute(
                """
                UPDATE private_accounts
                SET playtime_seconds = ?, playtime_points = ?, last_heartbeat_at = ?
                WHERE account_id = ?
                """,
                (new_total, new_balance, now, account_id),
            )
            self._conn.commit()
            updated = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            return {
                **self._public_account(updated),
                "earned_seconds": credited_sec,
                "earned_points": earned_pts,
            }

    # --- Playtime Store price overrides & purchases ---
    def get_store_price_override(self, product_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM store_price_overrides WHERE product_id = ?", (product_id,)
            ).fetchone()
            return dict(row) if row is not None else None

    def list_store_price_overrides(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM store_price_overrides ORDER BY product_id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def set_store_price_override(
        self,
        *,
        product_id: str,
        points_cost: int,
        title: str = "",
        description: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO store_price_overrides (product_id, points_cost, title, description, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    points_cost = excluded.points_cost,
                    title = excluded.title,
                    description = excluded.description,
                    updated_at = excluded.updated_at
                """,
                (product_id.strip(), max(0, int(points_cost)), title.strip(), description.strip(), now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM store_price_overrides WHERE product_id = ?",
                (product_id.strip(),),
            ).fetchone()
            return dict(row)

    def delete_store_price_override(self, product_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM store_price_overrides WHERE product_id = ?", (product_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def purchase_store_item(
        self,
        *,
        account_id: int,
        product_id: str,
        points_cost: int,
        item_title: str = "",
        member_id: int | None = None,
        auto_verify: bool = False,
    ) -> tuple[bool, dict[str, Any]]:
        cost = max(0, int(points_cost))
        now = time.time()
        with self._lock:
            acct = self._conn.execute(
                "SELECT * FROM private_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            if acct is None:
                return False, {"error": "account_not_found"}
            balance = int(acct["playtime_points"])
            if balance < cost:
                return False, {
                    "error": "insufficient_points",
                    "balance": balance,
                    "required": cost,
                    "missing": cost - balance,
                }
            new_balance = balance - cost
            receipt_token = f"sfp-pt-{secrets.token_hex(12)}"
            eff_member_id = member_id if member_id is not None else acct["member_id"]
            self._conn.execute(
                "UPDATE private_accounts SET playtime_points = ? WHERE account_id = ?",
                (new_balance, account_id),
            )
            status = "verified" if auto_verify else "purchased"
            verified_at = now if auto_verify else None
            cur = self._conn.execute(
                """
                INSERT INTO store_purchases (
                    account_id, member_id, product_id, item_title,
                    points_cost, receipt_token, status, created_at, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account_id,
                    eff_member_id,
                    product_id,
                    item_title or product_id,
                    cost,
                    receipt_token,
                    status,
                    now,
                    verified_at,
                ),
            )
            self._conn.commit()
            tx_id = int(cur.lastrowid)
            return True, {
                "tx_id": tx_id,
                "receipt_token": receipt_token,
                "product_id": product_id,
                "item_title": item_title or product_id,
                "cost": cost,
                "balance": new_balance,
            }

    def verify_store_receipt(self, receipt_token: str) -> dict[str, Any] | None:
        clean = (receipt_token or "").strip()
        if not clean:
            return None
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM store_purchases WHERE receipt_token = ?", (clean,)
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "verified":
                self._conn.execute(
                    "UPDATE store_purchases SET status = 'verified', verified_at = ? WHERE id = ?",
                    (now, int(row["id"])),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM store_purchases WHERE id = ?", (int(row["id"]),)
                ).fetchone()
            return dict(row)

    def list_store_purchases(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT p.*, a.username, a.display_name
                FROM store_purchases p
                LEFT JOIN private_accounts a ON a.account_id = p.account_id
                ORDER BY p.id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Party Boat leaderboards (SubSync 10499 BulkRequest)
    # ------------------------------------------------------------------
    def upsert_leaderboard_stat(
        self, member_id: int, stat1: int, stat2: int, stat3: int
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO leaderboard_stats (member_id, stat1, stat2, stat3, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(member_id) DO UPDATE SET
                    stat1 = excluded.stat1,
                    stat2 = excluded.stat2,
                    stat3 = excluded.stat3,
                    updated_at = excluded.updated_at
                """,
                (int(member_id), int(stat1), int(stat2), int(stat3), now),
            )
            self._conn.commit()

    def list_leaderboard_stats(
        self, offset: int = 0, limit: int = 100
    ) -> list[dict[str, Any]]:
        safe_offset = max(0, int(offset))
        safe_limit = max(1, min(500, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT member_id, stat1, stat2, stat3, updated_at
                FROM leaderboard_stats
                WHERE member_id > 0 AND member_id < 2147483647
                ORDER BY stat1 DESC, member_id ASC
                LIMIT ? OFFSET ?
                """,
                (safe_limit, safe_offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_leaderboard_enriched(self, limit: int = 100) -> list[dict[str, Any]]:
        safe_limit = max(1, min(500, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    l.member_id,
                    l.stat1 AS town_value,
                    l.stat2,
                    l.stat3,
                    l.updated_at,
                    COALESCE(a.username, '') AS username,
                    COALESCE(NULLIF(a.display_name, ''), NULLIF(m.display_name, ''), 'Town #' || l.member_id) AS display_name
                FROM leaderboard_stats l
                LEFT JOIN cloudcell_members m ON m.member_id = l.member_id
                LEFT JOIN private_accounts a ON a.member_id = l.member_id
                WHERE l.member_id > 0 AND l.member_id < 2147483647
                ORDER BY l.stat1 DESC, l.member_id ASC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Persistent key-value server settings (e.g. Playtime Economy rates)
    # ------------------------------------------------------------------
    def get_all_kv(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM server_kv").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}

    def set_kv(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO server_kv (key, value) VALUES (?, ?)",
                (str(key), str(value)),
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Traffic capture
    # ------------------------------------------------------------------
    def log_traffic(
        self,
        *,
        method: str,
        host: str,
        path: str,
        query: str,
        status_code: int,
        req_size: int,
        resp_size: int,
        note: str = "",
        req_preview: bytes = b"",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO traffic_log
                    (ts, method, host, path, query, status_code, req_size, resp_size, note, req_hex)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    method,
                    host,
                    path,
                    query,
                    status_code,
                    req_size,
                    resp_size,
                    note,
                    req_preview[:512].hex() if req_preview else "",
                ),
            )
            self._conn.commit()

    def recent_traffic(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM traffic_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def stats(self) -> dict[str, int]:
        with self._lock:
            devices = self._conn.execute("SELECT COUNT(*) FROM synergy_devices").fetchone()[0]
            members = self._conn.execute("SELECT COUNT(*) FROM cloudcell_members").fetchone()[0]
            requests = self._conn.execute("SELECT COUNT(*) FROM traffic_log").fetchone()[0]
            pending_gifts = self._conn.execute(
                "SELECT COUNT(*) FROM adhoc_gifts WHERE status = 'pending'"
            ).fetchone()[0]
            saves = self._conn.execute("SELECT COUNT(*) FROM cloud_saves").fetchone()[0]
            accounts = self._conn.execute("SELECT COUNT(*) FROM private_accounts").fetchone()[0]
            purchases = self._conn.execute("SELECT COUNT(*) FROM store_purchases").fetchone()[0]
            return {
                "synergy_devices": int(devices),
                "cloudcell_members": int(members),
                "logged_requests": int(requests),
                "pending_gifts": int(pending_gifts),
                "cloud_saves": int(saves),
                "private_accounts": int(accounts),
                "store_purchases": int(purchases),
            }
