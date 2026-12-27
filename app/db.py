import sqlite3
import datetime
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import List, Dict, Any, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
# Vercel only allows writes to /tmp, which is temporary and separate for each running instance
IS_VERCEL = bool(os.environ.get("VERCEL"))
DB_PATH = Path(os.environ.get("OCULA_DB_PATH") or (
    "/tmp/ocula_scans.db" if IS_VERCEL else ROOT_DIR / "data" / "ocula_scans.db"))
SEED_DEMO_DATA = os.environ.get("OCULA_DEMO_DATA") == "1"

ADMIN_USERNAME = "admin"
LEGACY_DEFAULT_PASSWORD = "admin123"
MIN_PASSWORD_LENGTH = 10
HASH_PREFIX = "scrypt$"


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"{HASH_PREFIX}{salt.hex()}${digest.hex()}"

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            filename TEXT NOT NULL,
            disease TEXT NOT NULL,
            confidence REAL NOT NULL,
            latency_ms REAL NOT NULL,
            status TEXT NOT NULL,
            thumbnail TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    # Older versions stored plain-text passwords and a shared default account.
    # Remove the default and hash anything else. There is no default password:
    # set one with scripts/set_admin_password.py.
    cursor.execute("SELECT id, password FROM admin_users")
    for row in cursor.fetchall():
        if row["password"].startswith(HASH_PREFIX):
            continue
        if row["password"].strip() == LEGACY_DEFAULT_PASSWORD:
            cursor.execute("DELETE FROM admin_users WHERE id = ?", (row["id"],))
        else:
            cursor.execute(
                "UPDATE admin_users SET password = ? WHERE id = ?",
                (hash_password(row["password"].strip()), row["id"])
            )

    # Optional made-up scans for demonstrating the dashboard
    cursor.execute("SELECT COUNT(*) as count FROM scans")
    count = cursor.fetchone()["count"]
    if count == 0 and SEED_DEMO_DATA:
        seed_data = [
            ("2026-10-31 10:14:22", "cataract_sample.jpg", "Cataract", 99.6, 14.8, "detected"),
            ("2026-10-31 10:35:10", "conjunctivitis_sample.jpg", "Conjunctivitis", 99.5, 13.2, "detected"),
            ("2026-10-31 11:02:44", "eyelid_sample.jpeg", "Eyelid Disorders", 99.8, 15.1, "detected"),
            ("2026-10-31 11:45:09", "normal_sample.jpg", "Normal", 99.5, 12.6, "detected"),
            ("2026-10-31 12:12:30", "uveitis_sample.jpg", "Uveitis", 99.0, 16.3, "detected"),
            ("2026-10-31 13:20:15", "patient_eye_087.jpg", "Cataract", 98.7, 14.2, "detected"),
            ("2026-10-31 14:05:52", "clinic_specimen_32.jpg", "Conjunctivitis", 97.9, 13.5, "detected"),
            ("2026-10-31 14:48:19", "screening_nov_04.jpg", "Normal", 98.4, 12.9, "detected"),
            ("2026-10-31 15:30:41", "acute_eye_09.jpg", "Uveitis", 96.8, 15.7, "detected"),
            ("2026-10-31 16:15:03", "margin_lesion_14.jpeg", "Eyelid Disorders", 98.1, 14.5, "detected"),
        ]
        for ts, fname, dis, conf, lat, st in seed_data:
            cursor.execute(
                "INSERT INTO scans (timestamp, filename, disease, confidence, latency_ms, status, thumbnail) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ts, fname, dis, conf, lat, st, "")
            )

    conn.commit()
    conn.close()

    # Hosted deployments set the admin password through the environment
    env_password = os.environ.get("OCULA_ADMIN_PASSWORD")
    if env_password:
        if len(env_password) >= MIN_PASSWORD_LENGTH:
            set_admin_password(env_password)
        else:
            print(f"[OCULA] OCULA_ADMIN_PASSWORD ignored: use at least {MIN_PASSWORD_LENGTH} characters.", flush=True)

def save_scan_record(filename: str, disease: str, confidence: float, latency_ms: float, status: str, thumbnail: str = "") -> int:
    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "INSERT INTO scans (timestamp, filename, disease, confidence, latency_ms, status, thumbnail) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now_str, filename, disease, round(confidence, 1), round(latency_ms, 1), status, thumbnail)
    )
    scan_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return scan_id

def get_admin_dashboard_stats() -> Dict[str, Any]:
    conn = get_connection()
    cursor = conn.cursor()

    # Total scans
    cursor.execute("SELECT COUNT(*) as total FROM scans")
    total_scans = cursor.fetchone()["total"]

    # Today's scans
    today_prefix = datetime.datetime.now().strftime("%Y-%m-%d")
    cursor.execute("SELECT COUNT(*) as today FROM scans WHERE timestamp LIKE ?", (f"{today_prefix}%",))
    today_scans = cursor.fetchone()["today"]

    # Average confidence
    cursor.execute("SELECT AVG(confidence) as avg_conf FROM scans WHERE status != 'inconclusive'")
    avg_conf_row = cursor.fetchone()
    avg_conf = round(avg_conf_row["avg_conf"], 1) if avg_conf_row and avg_conf_row["avg_conf"] else 0.0

    # High risk cases (Cataract + Uveitis)
    cursor.execute("SELECT COUNT(*) as high_risk FROM scans WHERE disease IN ('Cataract', 'Uveitis')")
    high_risk = cursor.fetchone()["high_risk"]

    # Disease breakdown counts
    cursor.execute("SELECT disease, COUNT(*) as count FROM scans GROUP BY disease")
    rows = cursor.fetchall()
    disease_counts = {
        "Cataract": 0,
        "Conjunctivitis": 0,
        "Eyelid Disorders": 0,
        "Normal": 0,
        "Uveitis": 0,
        "Inconclusive": 0
    }
    for r in rows:
        d_name = r["disease"]
        if d_name in ["Eyelid", "eyelid", "Eyelid issue"]:
            d_name = "Eyelid Disorders"
        if d_name in disease_counts:
            disease_counts[d_name] += r["count"]
        else:
            disease_counts[d_name] = r["count"]

    # Recent scans (latest 10)
    cursor.execute("SELECT id, timestamp, filename, disease, confidence, latency_ms, status, thumbnail FROM scans ORDER BY id DESC LIMIT 10")
    recent = [dict(r) for r in cursor.fetchall()]

    conn.close()
    return {
        "total_scans": total_scans,
        "today_scans": today_scans,
        "avg_confidence": avg_conf,
        "high_risk_cases": high_risk,
        "disease_counts": disease_counts,
        "recent_scans": recent,
        "last_sync": datetime.datetime.now().strftime("%I:%M:%S %p")
    }

def get_scans_history(limit: int = 100, search: str = "") -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    if search:
        query = "%" + search + "%"
        cursor.execute(
            "SELECT id, timestamp, filename, disease, confidence, latency_ms, status, thumbnail FROM scans WHERE filename LIKE ? OR disease LIKE ? ORDER BY id DESC LIMIT ?",
            (query, query, limit)
        )
    else:
        cursor.execute(
            "SELECT id, timestamp, filename, disease, confidence, latency_ms, status, thumbnail FROM scans ORDER BY id DESC LIMIT ?",
            (limit,)
        )
    scans = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return scans

def delete_scan_record(scan_id: int) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
    conn.commit()
    success = cursor.rowcount > 0
    conn.close()
    return success

def set_admin_password(password: str) -> None:
    """Create the admin account or replace its password."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
    conn = get_connection()
    conn.execute(
        "INSERT INTO admin_users (username, password) VALUES (?, ?) "
        "ON CONFLICT(username) DO UPDATE SET password = excluded.password",
        (ADMIN_USERNAME, hash_password(password))
    )
    conn.commit()
    conn.close()

def get_password_hash(username: str) -> Optional[str]:
    conn = get_connection()
    row = conn.execute("SELECT password FROM admin_users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return row["password"] if row else None

def verify_admin(username: str, password: str) -> Optional[str]:
    """Return the stored password hash if the credentials are correct, otherwise None."""
    stored = get_password_hash(username)
    # Hash even for unknown users so response time does not reveal valid usernames
    salt = bytes.fromhex(stored.split("$")[1]) if stored else bytes(16)
    candidate = hash_password(password, salt)
    return stored if stored and hmac.compare_digest(candidate, stored) else None

