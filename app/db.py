import sqlite3
import datetime
import hashlib
import hmac
import json
import os
import secrets
import urllib.request
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
# Vercel only allows writes to /tmp, which is temporary and separate for each running instance
IS_VERCEL = bool(os.environ.get("VERCEL"))
DB_PATH = Path(os.environ.get("OCULA_DB_PATH") or (
    "/tmp/ocula_scans.db" if IS_VERCEL else ROOT_DIR / "data" / "ocula_scans.db"))
# Address of the hosted database gateway. When empty, scans are stored in the local file above.
HISTORY_URL = os.environ.get("OCULA_HISTORY_URL", "").rstrip("/")
# Identity token that Vercel adds to each request. It authenticates the app to the gateway.
vercel_token: ContextVar[str] = ContextVar("vercel_token", default="")
SEED_DEMO_DATA = os.environ.get("OCULA_DEMO_DATA") == "1"

ADMIN_USERNAME = "admin"
LEGACY_DEFAULT_PASSWORD = "admin123"
MIN_PASSWORD_LENGTH = 10
HASH_PREFIX = "scrypt$"
SCAN_COLUMNS = "id, timestamp, filename, disease, confidence, latency_ms, status, thumbnail"


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"{HASH_PREFIX}{salt.hex()}${digest.hex()}"

# -------------------------------------------------------------
# Storage backends: a local SQLite file, or a hosted Cloudflare D1 database
# reached through the gateway in database/worker.js. Both speak the same SQL.
# -------------------------------------------------------------
Statement = Tuple[str, Sequence[Any]]


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def run_local(statements: Sequence[Statement]) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        with conn:
            results = []
            for sql, params in statements:
                cursor = conn.execute(sql, params)
                results.append({
                    "rows": [dict(r) for r in cursor.fetchall()],
                    "last_id": cursor.lastrowid,
                    "changes": cursor.rowcount,
                })
            return results
    finally:
        conn.close()


def run_hosted(statements: Sequence[Statement]) -> List[Dict[str, Any]]:
    body = json.dumps({"statements": [{"sql": sql, "params": list(params)} for sql, params in statements]})
    request = urllib.request.Request(
        f"{HISTORY_URL}/query",
        data=body.encode("utf-8"),
        headers={
            "Authorization": f"Bearer {vercel_token.get()}",
            "Content-Type": "application/json",
            "User-Agent": "ocula",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)["results"]


def run(*statements: Statement) -> List[Dict[str, Any]]:
    """Run all statements in one transaction and return their rows, last_id and changes."""
    return run_hosted(statements) if HISTORY_URL else run_local(statements)


def current_timestamp() -> str:
    # Hosted servers run in UTC, which the trailing Z tells the admin page
    if HISTORY_URL:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    if HISTORY_URL:
        return  # created once from database/schema.sql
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

def save_scan_record(filename: str, disease: str, confidence: float, latency_ms: float, status: str, thumbnail: str = "") -> int:
    result = run((
        "INSERT INTO scans (timestamp, filename, disease, confidence, latency_ms, status, thumbnail) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (current_timestamp(), filename, disease, round(confidence, 1), round(latency_ms, 1), status, thumbnail)
    ))[0]
    return result["last_id"]


def get_admin_dashboard_stats() -> Dict[str, Any]:
    totals, by_disease, recent = run(
        ("""
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(timestamp LIKE ?), 0) AS today,
                   AVG(CASE WHEN status = 'detected' THEN confidence END) AS avg_conf,
                   COALESCE(SUM(disease IN ('Cataract', 'Uveitis')), 0) AS high_risk
            FROM scans
        """, (f"{current_timestamp()[:10]}%",)),
        ("SELECT disease, COUNT(*) AS count FROM scans GROUP BY disease", ()),
        (f"SELECT {SCAN_COLUMNS} FROM scans ORDER BY id DESC LIMIT 10", ()),
    )

    disease_counts = {
        "Cataract": 0,
        "Conjunctivitis": 0,
        "Eyelid Disorders": 0,
        "Normal": 0,
        "Uveitis": 0,
        "Inconclusive": 0
    }
    for row in by_disease["rows"]:
        name = "Eyelid Disorders" if row["disease"] in ("Eyelid", "eyelid", "Eyelid issue") else row["disease"]
        disease_counts[name] = disease_counts.get(name, 0) + row["count"]

    summary = totals["rows"][0]
    return {
        "total_scans": summary["total"],
        "today_scans": summary["today"],
        "avg_confidence": round(summary["avg_conf"] or 0.0, 1),
        "high_risk_cases": summary["high_risk"],
        "disease_counts": disease_counts,
        "recent_scans": recent["rows"],
        "last_sync": current_timestamp()
    }


def get_scans_history(limit: int = 100, search: str = "") -> List[Dict[str, Any]]:
    pattern = f"%{search}%"
    return run((
        f"SELECT {SCAN_COLUMNS} FROM scans WHERE filename LIKE ? OR disease LIKE ? ORDER BY id DESC LIMIT ?",
        (pattern, pattern, limit)
    ))[0]["rows"]


def delete_scan_record(scan_id: int) -> bool:
    return run(("DELETE FROM scans WHERE id = ?", (scan_id,)))[0]["changes"] > 0


# -------------------------------------------------------------
# Admin account: OCULA_ADMIN_PASSWORD if set, otherwise the local database
# -------------------------------------------------------------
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

def hash_env_password() -> Optional[str]:
    password = os.environ.get("OCULA_ADMIN_PASSWORD", "")
    if password and len(password) < MIN_PASSWORD_LENGTH:
        print(f"[OCULA] OCULA_ADMIN_PASSWORD ignored: use at least {MIN_PASSWORD_LENGTH} characters.", flush=True)
        return None
    return hash_password(password) if password else None


ENV_PASSWORD_HASH = hash_env_password()


def get_password_hash(username: str) -> Optional[str]:
    if ENV_PASSWORD_HASH or HISTORY_URL:
        return ENV_PASSWORD_HASH if username == ADMIN_USERNAME else None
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

