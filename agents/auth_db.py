"""SQLite persistence, PBKDF2 authentication, RBAC, company pricing settings, and EPC project CRM."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "outputs" / "solaragent_saas.db"

VALID_ROLES = {"admin", "engineer", "sales"}
VALID_PROJECT_STATUSES = {
    "draft",
    "engineering_review",
    "proposal_sent",
    "pending_approval",
    "approved",
    "rejected",
}

ROLE_LABELS_TR = {
    "admin": "Sistem Yöneticisi (Admin)",
    "engineer": "GES Proje Mühendisi",
    "sales": "EPC Satış Temsilcisi",
}

STATUS_LABELS_TR = {
    "draft": "Taslak",
    "engineering_review": "Mühendislik İncelemede",
    "proposal_sent": "Müşteriye Teklif Sunuldu",
    "pending_approval": "Admin Onayı Bekliyor",
    "approved": "Onaylandı / Sözleşme",
    "rejected": "İptal / Kaybedildi",
}

_PBKDF2_ITERATIONS = 200_000
_SESSION_TTL_SECONDS = 7 * 24 * 3600  # 7 days


def get_db_path() -> Path:
    custom = os.getenv("SOLARAGENT_DB_PATH", "").strip()
    path = Path(custom) if custom else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


@contextmanager
def _db_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(get_db_path()), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Password Hashing & Session Tokens ────────────────────────────────────────

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_s, salt_hex, dk_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# ── Schema Initialization & Seeding ──────────────────────────────────────────

def init_saas_db() -> None:
    """Create tables if missing and seed default Admin/Engineer/Sales accounts & sample projects."""
    with _db_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'engineer', 'sales')),
                title TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS company_settings (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                company_name TEXT NOT NULL,
                usd_try_rate REAL NOT NULL,
                tier_land_5mw_usd REAL NOT NULL,
                tier_land_2mw_usd REAL NOT NULL,
                tier_land_500kw_usd REAL NOT NULL,
                tier_land_small_usd REAL NOT NULL,
                tier_roof_1mw_usd REAL NOT NULL,
                tier_roof_250kw_usd REAL NOT NULL,
                tier_roof_small_usd REAL NOT NULL,
                sales_max_discount_pct REAL NOT NULL,
                enabled_panel_watts TEXT NOT NULL,
                contact_phone TEXT NOT NULL,
                contact_email TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                city TEXT NOT NULL,
                parcel_label TEXT NOT NULL DEFAULT '',
                installation_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                discount_pct REAL NOT NULL DEFAULT 0.0,
                notes TEXT NOT NULL DEFAULT '',
                gross_area_m2 REAL NOT NULL DEFAULT 0.0,
                panel_count INTEGER NOT NULL DEFAULT 0,
                panel_watt_p INTEGER NOT NULL DEFAULT 550,
                system_kwp REAL NOT NULL DEFAULT 0.0,
                inverter_kw_ac REAL NOT NULL DEFAULT 0.0,
                transformer_kva INTEGER NOT NULL DEFAULT 0,
                annual_production_kwh REAL NOT NULL DEFAULT 0.0,
                base_capex_usd REAL NOT NULL DEFAULT 0.0,
                capex_usd REAL NOT NULL DEFAULT 0.0,
                capex_tl REAL NOT NULL DEFAULT 0.0,
                payback_years REAL NOT NULL DEFAULT 0.0,
                request_payload_json TEXT NOT NULL,
                result_summary_json TEXT NOT NULL,
                owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                owner_name TEXT NOT NULL,
                owner_role TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT NOT NULL,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS project_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                user_id INTEGER,
                sender_name TEXT NOT NULL,
                sender_role TEXT NOT NULL,
                message TEXT NOT NULL,
                decision_tag TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )

        now = _now_iso()

        # Safe schema migration: add logo_path column if upgrading an existing DB
        cols = {r[1] for r in conn.execute("PRAGMA table_info(company_settings)").fetchall()}
        if "logo_path" not in cols:
            conn.execute("ALTER TABLE company_settings ADD COLUMN logo_path TEXT NOT NULL DEFAULT ''")

        # 1. Seed Company Settings singleton
        row_cs = conn.execute("SELECT id FROM company_settings WHERE id = 1").fetchone()
        if not row_cs:
            default_rate = float(os.getenv("USD_TRY_RATE", "34.50"))
            conn.execute(
                """
                INSERT INTO company_settings (
                    id, company_name, usd_try_rate,
                    tier_land_5mw_usd, tier_land_2mw_usd, tier_land_500kw_usd, tier_land_small_usd,
                    tier_roof_1mw_usd, tier_roof_250kw_usd, tier_roof_small_usd,
                    sales_max_discount_pct, enabled_panel_watts,
                    contact_phone, contact_email, updated_at, updated_by
                ) VALUES (1, ?, ?, 530.0, 570.0, 640.0, 760.0, 600.0, 660.0, 700.0, 8.0,
                          '550,585,600,620,650,700', '+90 (312) 444 0 437', 'teklif@solaragent.ai', ?, 'System')
                """,
                ("SolarAgent Mühendislik A.Ş.", default_rate, now),
            )

        # 2. Seed Default Users (Admin, Engineer, Sales)
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            seed_users = [
                (
                    "admin@solaragent.ai",
                    "Muhammed Taha Karatopak",
                    hash_password("Admin2026!"),
                    "admin",
                    "Kurucu & Sistem Yöneticisi",
                ),
                (
                    "muhendis@solaragent.ai",
                    "Ahmet Yılmaz",
                    hash_password("Muhendis2026!"),
                    "engineer",
                    "Kıdemli GES Proje Mühendisi",
                ),
                (
                    "satis@solaragent.ai",
                    "Zeynep Kaya",
                    hash_password("Satis2026!"),
                    "sales",
                    "Kurumsal EPC Satış Yöneticisi",
                ),
            ]
            for email, name, pw_hash, role, title in seed_users:
                conn.execute(
                    """
                    INSERT INTO users (email, full_name, password_hash, role, title, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (email, name, pw_hash, role, title, now),
                )
            conn.execute(
                """
                INSERT INTO audit_logs (user_id, user_name, role, action, detail, created_at)
                VALUES (1, 'Muhammed Taha Karatopak', 'admin', 'SYSTEM_INIT',
                        'B2B SaaS veritabanı ve varsayılan Admin / Mühendis / Satış hesapları oluşturuldu.', ?)
                """,
                (now,),
            )

        # 3. Seed 2 Realistic Sample CRM Projects (fully restorable in 3D Studio!)
        proj_count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        if proj_count == 0:
            p1_req = {
                "installation_type": "land_parcel",
                "latlon_outer": [
                    [37.87537, 32.57337], [37.87531, 32.57332], [37.87525, 32.57335],
                    [37.87481, 32.57377], [37.87447, 32.57410], [37.87439, 32.57419],
                    [37.87438, 32.57431], [37.87443, 32.57444], [37.87518, 32.57548],
                    [37.87528, 32.57555], [37.87539, 32.57554], [37.87598, 32.57497],
                    [37.87603, 32.57485], [37.87601, 32.57472], [37.87547, 32.57351],
                ],
                "latlon_extra": [],
                "latlon_obstacles": [],
                "tilt_deg": 30.0,
                "panel_watt_p": 620,
                "table_layout": "AUTO",
                "land_setback_m": 5.0,
                "bill_preset_id": "konya",
            }
            p1_res = {
                "inverter_summary": "14×125 kW + 1×50 kW (1800 kW AC)",
                "transformer_summary": "1×2.500 kVA 34.5/0.4 kV Beton Köşk",
                "executive_summary": "Konya Karatay 19410/10 resmi TKGM parseli üzerinde 2.09 MWp arazi GES teklifi.",
            }
            conn.execute(
                """
                INSERT INTO projects (
                    project_code, title, customer_name, city, parcel_label,
                    installation_type, status, discount_pct, notes,
                    gross_area_m2, panel_count, panel_watt_p, system_kwp,
                    inverter_kw_ac, transformer_kva, annual_production_kwh,
                    base_capex_usd, capex_usd, capex_tl, payback_years,
                    request_payload_json, result_summary_json,
                    owner_user_id, owner_name, owner_role, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "GES-2026-001",
                    "Karatay 19410/10 Arazi GES (24.5 Dönüm)",
                    "Anadolu Tekstil San. Tic. A.Ş.",
                    "Konya",
                    "19410/10",
                    "land_parcel",
                    "pending_approval",
                    3.0,
                    "Müşteriye 1×2500 kVA trafo köşkü dahil anahtar teslim ön teklif iletildi.",
                    24511.4,
                    3370,
                    620,
                    2089.40,
                    1800.0,
                    2500,
                    3510192.0,
                    1190958.0,
                    1155229.0,
                    39855400.0,
                    2.71,
                    json.dumps(p1_req, ensure_ascii=False),
                    json.dumps(p1_res, ensure_ascii=False),
                    3,
                    "Zeynep Kaya",
                    "sales",
                    now,
                    now,
                ),
            )

            p2_req = {
                "installation_type": "rooftop",
                "roof_type": "gable",
                "roof_pitch_deg": 18.0,
                "gable_use_both_sides": True,
                "latlon_outer": [
                    [38.45810, 27.36510], [38.45824, 27.36568],
                    [38.45854, 27.36556], [38.45840, 27.36498],
                ],
                "latlon_extra": [],
                "latlon_obstacles": [],
                "tilt_deg": 18.0,
                "panel_watt_p": 585,
                "bill_preset_id": "izmir",
            }
            p2_res = {
                "inverter_summary": "2×100 kW + 1×20 kW (220 kW AC)",
                "transformer_summary": "1×250 kVA 34.5/0.4 kV Beton Köşk",
                "executive_summary": "İzmir Kemalpaşa Lojistik Deposu beşik çatı GES mühendislik onayı tamamlandı.",
            }
            conn.execute(
                """
                INSERT INTO projects (
                    project_code, title, customer_name, city, parcel_label,
                    installation_type, status, discount_pct, notes,
                    gross_area_m2, panel_count, panel_watt_p, system_kwp,
                    inverter_kw_ac, transformer_kva, annual_production_kwh,
                    base_capex_usd, capex_usd, capex_tl, payback_years,
                    request_payload_json, result_summary_json,
                    owner_user_id, owner_name, owner_role, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "GES-2026-002",
                    "Kemalpaşa Lojistik Beşik Çatı GES",
                    "Ege Lojistik Depolama A.Ş.",
                    "İzmir",
                    "OSB Çatı",
                    "rooftop",
                    "approved",
                    0.0,
                    "Statik çatı onayı alındı, çift yüzey beşik çatı yerleşimi sözleşmeye bağlandı.",
                    1740.0,
                    440,
                    585,
                    257.40,
                    220.0,
                    250,
                    416988.0,
                    169884.0,
                    169884.0,
                    5861000.0,
                    3.22,
                    json.dumps(p2_req, ensure_ascii=False),
                    json.dumps(p2_res, ensure_ascii=False),
                    2,
                    "Ahmet Yılmaz",
                    "engineer",
                    now,
                    now,
                ),
            )

        msg_count = conn.execute("SELECT COUNT(*) FROM project_messages").fetchone()[0]
        if msg_count == 0:
            p1_exists = conn.execute("SELECT id FROM projects WHERE id = 1").fetchone()
            if p1_exists:
                conn.executemany(
                    """
                    INSERT INTO project_messages (
                        project_id, user_id, sender_name, sender_role, message, decision_tag, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            1,
                            2,
                            "Ahmet Yılmaz",
                            "engineer",
                            "Karatay 19410/10 sahasında 5m çekme mesafesi ve 1×2500 kVA trafo köşkü parsel sınırları içinde doğrulandı.",
                            "",
                            now,
                        ),
                        (
                            1,
                            3,
                            "Zeynep Kaya",
                            "sales",
                            "Müşteri %3 kurumsal iskonto ile sözleşmeye hazır. Teklifi gönderdim, son onayınızı rica ederim.",
                            "request_approval",
                            now,
                        ),
                    ],
                )
            p2_exists = conn.execute("SELECT id FROM projects WHERE id = 2").fetchone()
            if p2_exists:
                conn.execute(
                    """
                    INSERT INTO project_messages (
                        project_id, user_id, sender_name, sender_role, message, decision_tag, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        2,
                        1,
                        "Muhammed Taha Karatopak",
                        "admin",
                        "Statik beşik çatı raporu ve fiyatlandırma uygun, sözleşme onayı verildi.",
                        "approve",
                        now,
                    ),
                )


# ── Audit Logging ────────────────────────────────────────────────────────────

def log_audit(user: Optional[dict[str, Any]], action: str, detail: str) -> None:
    uid = user["id"] if user else None
    uname = user["full_name"] if user else "Misafir"
    role = user["role"] if user else "guest"
    with _db_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (user_id, user_name, role, action, detail, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (uid, uname, role, action, detail, _now_iso()),
        )


def list_audit_logs(limit: int = 40) -> list[dict[str, Any]]:
    init_saas_db()
    with _db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (max(1, min(200, limit)),),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Authentication & User Management ─────────────────────────────────────────

def _user_row_to_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d.pop("password_hash", None)
    d["is_active"] = bool(d.get("is_active", 1))
    d["role_label"] = ROLE_LABELS_TR.get(d["role"], d["role"])
    return d


def authenticate_user(email: str, password: str) -> Optional[dict[str, Any]]:
    """Verify credentials and issue a 7-day DB-backed session token."""
    init_saas_db()
    norm_email = (email or "").strip().lower()
    if not norm_email or not password:
        return None

    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE LOWER(email) = ?", (norm_email,)).fetchone()
        if not row or not row["is_active"]:
            return None
        if not verify_password(password, row["password_hash"]):
            return None

        raw_token = secrets.token_urlsafe(32)
        t_hash = _hash_token(raw_token)
        expires = int(time.time()) + _SESSION_TTL_SECONDS
        now = _now_iso()
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (t_hash, row["id"], expires, now),
        )
        user_pub = _user_row_to_public(row)

    log_audit(user_pub, "LOGIN", f"{user_pub['email']} ({user_pub['role_label']}) giriş yaptı.")
    return {"token": raw_token, "expires_at": expires, "user": user_pub}


def get_user_by_token(raw_token: Optional[str]) -> Optional[dict[str, Any]]:
    if not raw_token:
        return None
    init_saas_db()
    t_hash = _hash_token(raw_token.strip())
    now_ts = int(time.time())
    with _db_conn() as conn:
        row = conn.execute(
            """
            SELECT u.* FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1
            """,
            (t_hash, now_ts),
        ).fetchone()
        return _user_row_to_public(row) if row else None


def revoke_token(raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    init_saas_db()
    t_hash = _hash_token(raw_token.strip())
    with _db_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (t_hash,))


def list_users() -> list[dict[str, Any]]:
    init_saas_db()
    with _db_conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        return [_user_row_to_public(r) for r in rows]


def create_user(
    email: str,
    full_name: str,
    password: str,
    role: str,
    title: str,
    actor: dict[str, Any],
) -> dict[str, Any]:
    init_saas_db()
    norm_email = email.strip().lower()
    if "@" not in norm_email or len(norm_email) < 5:
        raise ValueError("Geçerli bir kurumsal e-posta adresi girin.")
    if len(password) < 6:
        raise ValueError("Şifre en az 6 karakter olmalıdır.")
    if role not in VALID_ROLES:
        raise ValueError(f"Geçersiz rol: {role}")
    clean_name = full_name.strip()
    if len(clean_name) < 2:
        raise ValueError("Ad Soyad alanı boş bırakılamaz.")

    now = _now_iso()
    pw_hash = hash_password(password)
    with _db_conn() as conn:
        exists = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (norm_email,)).fetchone()
        if exists:
            raise ValueError("Bu e-posta adresiyle kayıtlı bir kullanıcı zaten mevcut.")
        cur = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, title, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (norm_email, clean_name, pw_hash, role, title.strip() or ROLE_LABELS_TR[role], now),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        created = _user_row_to_public(row)

    log_audit(actor, "USER_CREATE", f"Yeni kullanıcı eklendi: {created['full_name']} ({created['email']} - {role})")
    return created


def update_user_account(
    target_user_id: int,
    role: Optional[str],
    title: Optional[str],
    is_active: Optional[bool],
    new_password: Optional[str],
    actor: dict[str, Any],
) -> dict[str, Any]:
    init_saas_db()
    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if not row:
            raise ValueError("Kullanıcı bulunamadı.")
        if target_user_id == actor["id"] and is_active is False:
            raise ValueError("Kendi aktif yönetici hesabınızı pasife alamazsınız.")
        if target_user_id == actor["id"] and role and role != "admin":
            raise ValueError("Kendi yönetici yetkinizi kaldıramazsınız.")

        next_role = role if (role in VALID_ROLES) else row["role"]
        next_title = title.strip() if title is not None else row["title"]
        next_active = (1 if is_active else 0) if is_active is not None else row["is_active"]

        if new_password and len(new_password.strip()) > 0:
            if len(new_password.strip()) < 6:
                raise ValueError("Yeni şifre en az 6 karakter olmalıdır.")
            pw_hash = hash_password(new_password.strip())
            conn.execute(
                "UPDATE users SET role = ?, title = ?, is_active = ?, password_hash = ? WHERE id = ?",
                (next_role, next_title, next_active, pw_hash, target_user_id),
            )
        else:
            conn.execute(
                "UPDATE users SET role = ?, title = ?, is_active = ? WHERE id = ?",
                (next_role, next_title, next_active, target_user_id),
            )

        if not next_active:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_user_id,))

        updated = _user_row_to_public(
            conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        )

    log_audit(actor, "USER_UPDATE", f"Kullanıcı güncellendi: {updated['email']} (rol={next_role}, aktif={bool(next_active)})")
    return updated


def delete_user_account(target_user_id: int, actor: dict[str, Any]) -> None:
    """Permanently delete a team account (Admin only, self-delete blocked, projects preserved)."""
    init_saas_db()
    if target_user_id == actor["id"]:
        raise ValueError("Kendi aktif yönetici hesabınızı silemezsiniz.")
    with _db_conn() as conn:
        row = conn.execute("SELECT email, full_name, role FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if not row:
            raise ValueError("Silinecek kullanıcı bulunamadı.")
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
    log_audit(actor, "USER_DELETE", f"Kullanıcı kalıcı olarak silindi: {row['full_name']} ({row['email']} - {row['role']})")


# ── Company Master Pricing & Catalog Settings ────────────────────────────────

def get_company_settings() -> dict[str, Any]:
    init_saas_db()
    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM company_settings WHERE id = 1").fetchone()
        d = dict(row)
        watts = [
            int(x.strip())
            for x in (d.get("enabled_panel_watts") or "550,585,600,620,650,700").split(",")
            if x.strip().isdigit()
        ]
        d["panel_options"] = watts or [550, 585, 600, 620, 650, 700]
        logo_p = (d.get("logo_path") or "").strip()
        d["has_logo"] = bool(logo_p and Path(logo_p).is_file())
        return d


def set_company_logo(logo_path: str, actor: dict[str, Any]) -> dict[str, Any]:
    init_saas_db()
    now = _now_iso()
    with _db_conn() as conn:
        conn.execute(
            "UPDATE company_settings SET logo_path = ?, updated_at = ?, updated_by = ? WHERE id = 1",
            (logo_path, now, actor["full_name"]),
        )
    action_msg = "Kurumsal teklif logosu yüklendi." if logo_path else "Kurumsal teklif logosu kaldırıldı."
    log_audit(actor, "LOGO_UPDATE", action_msg)
    return get_company_settings()


def update_company_settings(updates: dict[str, Any], actor: dict[str, Any]) -> dict[str, Any]:
    init_saas_db()
    cur = get_company_settings()
    allowed_fields = {
        "company_name",
        "usd_try_rate",
        "tier_land_5mw_usd",
        "tier_land_2mw_usd",
        "tier_land_500kw_usd",
        "tier_land_small_usd",
        "tier_roof_1mw_usd",
        "tier_roof_250kw_usd",
        "tier_roof_small_usd",
        "sales_max_discount_pct",
        "enabled_panel_watts",
        "contact_phone",
        "contact_email",
    }
    merged = {k: updates.get(k, cur[k]) for k in allowed_fields}
    if float(merged["usd_try_rate"]) <= 1.0:
        raise ValueError("USD/TRY kuru 1.0'dan büyük olmalıdır.")
    max_disc = float(merged["sales_max_discount_pct"])
    if max_disc < 0.0 or max_disc > 35.0:
        raise ValueError("Satış maksimum indirim oranı %0 ile %35 arasında olmalıdır.")

    watts_clean = ",".join(
        str(int(x.strip()))
        for x in str(merged["enabled_panel_watts"]).split(",")
        if x.strip().isdigit() and 200 <= int(x.strip()) <= 1000
    )
    if not watts_clean:
        raise ValueError("En az bir geçerli panel gücü (Wp) aktif olmalıdır.")
    merged["enabled_panel_watts"] = watts_clean

    now = _now_iso()
    with _db_conn() as conn:
        conn.execute(
            """
            UPDATE company_settings SET
                company_name = ?,
                usd_try_rate = ?,
                tier_land_5mw_usd = ?,
                tier_land_2mw_usd = ?,
                tier_land_500kw_usd = ?,
                tier_land_small_usd = ?,
                tier_roof_1mw_usd = ?,
                tier_roof_250kw_usd = ?,
                tier_roof_small_usd = ?,
                sales_max_discount_pct = ?,
                enabled_panel_watts = ?,
                contact_phone = ?,
                contact_email = ?,
                updated_at = ?,
                updated_by = ?
            WHERE id = 1
            """,
            (
                str(merged["company_name"]).strip() or "SolarAgent Mühendislik A.Ş.",
                float(merged["usd_try_rate"]),
                float(merged["tier_land_5mw_usd"]),
                float(merged["tier_land_2mw_usd"]),
                float(merged["tier_land_500kw_usd"]),
                float(merged["tier_land_small_usd"]),
                float(merged["tier_roof_1mw_usd"]),
                float(merged["tier_roof_250kw_usd"]),
                float(merged["tier_roof_small_usd"]),
                max_disc,
                watts_clean,
                str(merged["contact_phone"]).strip(),
                str(merged["contact_email"]).strip(),
                now,
                actor["full_name"],
            ),
        )

    log_audit(
        actor,
        "SETTINGS_UPDATE",
        f"Şirket fiyat/kur ayarları güncellendi (USD/TRY={merged['usd_try_rate']}, 5MW+=${merged['tier_land_5mw_usd']}/kWp).",
    )
    return get_company_settings()


# ── Projects CRM & Engineering Archive ───────────────────────────────────────

def _project_row_to_dict(row: sqlite3.Row, include_blobs: bool = False) -> dict[str, Any]:
    d = dict(row)
    d["status_label"] = STATUS_LABELS_TR.get(d["status"], d["status"])
    d["owner_role_label"] = ROLE_LABELS_TR.get(d["owner_role"], d["owner_role"])
    if include_blobs:
        try:
            d["request_payload"] = json.loads(d.pop("request_payload_json") or "{}")
        except Exception:
            d["request_payload"] = {}
        try:
            d["result_summary"] = json.loads(d.pop("result_summary_json") or "{}")
        except Exception:
            d["result_summary"] = {}
    else:
        d.pop("request_payload_json", None)
        try:
            d["result_summary"] = json.loads(d.pop("result_summary_json") or "{}")
        except Exception:
            d["result_summary"] = {}
    return d


def list_projects(user: dict[str, Any], status_filter: str = "", search_q: str = "") -> list[dict[str, Any]]:
    init_saas_db()
    clauses: list[str] = []
    params: list[Any] = []

    if status_filter and status_filter in VALID_PROJECT_STATUSES:
        clauses.append("status = ?")
        params.append(status_filter)

    if search_q and search_q.strip():
        q = f"%{search_q.strip().lower()}%"
        clauses.append("(LOWER(title) LIKE ? OR LOWER(customer_name) LIKE ? OR LOWER(city) LIKE ? OR LOWER(project_code) LIKE ? OR LOWER(parcel_label) LIKE ?)")
        params.extend([q, q, q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _db_conn() as conn:
        rows = conn.execute(f"SELECT * FROM projects {where_sql} ORDER BY id DESC", params).fetchall()
        msg_counts = {
            r["project_id"]: r["cnt"]
            for r in conn.execute("SELECT project_id, COUNT(*) AS cnt FROM project_messages GROUP BY project_id").fetchall()
        }
        items = []
        for r in rows:
            d = _project_row_to_dict(r, include_blobs=False)
            d["message_count"] = int(msg_counts.get(d["id"], 0))
            items.append(d)
        return items


def get_project_by_id(project_id: int) -> Optional[dict[str, Any]]:
    init_saas_db()
    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return _project_row_to_dict(row, include_blobs=True) if row else None


def save_project(
    data: dict[str, Any],
    actor: dict[str, Any],
    project_id: Optional[int] = None,
) -> dict[str, Any]:
    """Create or update a saved GES project in the CRM archive with role-enforced discount caps."""
    init_saas_db()
    settings = get_company_settings()
    discount_pct = float(data.get("discount_pct") or 0.0)
    if discount_pct < 0.0:
        discount_pct = 0.0
    if actor["role"] == "sales" and discount_pct > float(settings["sales_max_discount_pct"]):
        raise ValueError(
            f"Satış yetkisiyle en fazla %{settings['sales_max_discount_pct']} indirim uygulanabilir. "
            "Daha yüksek indirim için Admin onayı gerekir."
        )
    if discount_pct > 40.0:
        raise ValueError("İndirim oranı %40'ı aşamaz.")

    status = data.get("status") or "draft"
    if status not in VALID_PROJECT_STATUSES:
        status = "draft"
    if status == "approved" and actor["role"] != "admin":
        status = "pending_approval"

    req_payload = data.get("request_payload") or {}
    res_summary = data.get("result_summary") or {}
    geom = res_summary.get("geometry_result") or {}
    fin = res_summary.get("financial_result") or {}
    bill = res_summary.get("bill_data") or {}

    title = (data.get("title") or "").strip() or f"{bill.get('subscriber_name', 'Müşteri')} GES Projesi"
    customer = (data.get("customer_name") or "").strip() or bill.get("subscriber_name", "Müşteri Tesisi")
    city = (data.get("city") or "").strip() or bill.get("city", "Konya")
    parcel_label = (data.get("parcel_label") or "").strip()
    inst_type = req_payload.get("installation_type") or geom.get("installation_type") or "rooftop"
    notes = (data.get("notes") or "").strip()

    gross_area = float(geom.get("gross_area_m2") or data.get("gross_area_m2") or 0.0)
    panel_count = int(geom.get("panel_count") or data.get("panel_count") or 0)
    panel_watt = int(geom.get("panel_watt_p") or req_payload.get("panel_watt_p") or 550)
    sys_kwp = float(geom.get("system_kwp") or data.get("system_kwp") or 0.0)
    inv_ac = float(geom.get("inverter_kw_ac") or data.get("inverter_kw_ac") or 0.0)
    tr_kva = int(geom.get("transformer_kva") or data.get("transformer_kva") or 0)
    ann_prod = float(fin.get("annual_production_kwh") or data.get("annual_production_kwh") or 0.0)

    raw_capex_usd = float(fin.get("capex_usd") or data.get("base_capex_usd") or 0.0)
    discounted_usd = round(raw_capex_usd * (1.0 - discount_pct / 100.0), 2)
    usd_try = float(fin.get("usd_try_rate") or settings["usd_try_rate"])
    discounted_tl = round(discounted_usd * usd_try, 2)
    ann_sav_tl = float(fin.get("annual_savings_tl") or 0.0)
    payback = (
        round(discounted_tl / ann_sav_tl, 2)
        if ann_sav_tl > 0
        else float(fin.get("payback_years") or 0.0)
    )

    compact_summary = {
        "inverter_summary": geom.get("inverter_summary") or res_summary.get("inverter_summary", ""),
        "transformer_summary": geom.get("transformer_summary") or res_summary.get("transformer_summary", ""),
        "table_layout": geom.get("table_layout", ""),
        "executive_summary": res_summary.get("executive_summary", ""),
        "bom_summary": geom.get("bom_summary") or res_summary.get("bom_summary", []),
    }

    now = _now_iso()
    with _db_conn() as conn:
        if project_id:
            existing = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not existing:
                raise ValueError("Güncellenecek proje bulunamadı.")
            conn.execute(
                """
                UPDATE projects SET
                    title = ?, customer_name = ?, city = ?, parcel_label = ?,
                    installation_type = ?, status = ?, discount_pct = ?, notes = ?,
                    gross_area_m2 = ?, panel_count = ?, panel_watt_p = ?, system_kwp = ?,
                    inverter_kw_ac = ?, transformer_kva = ?, annual_production_kwh = ?,
                    base_capex_usd = ?, capex_usd = ?, capex_tl = ?, payback_years = ?,
                    request_payload_json = ?, result_summary_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    title, customer, city, parcel_label,
                    inst_type, status, discount_pct, notes,
                    gross_area, panel_count, panel_watt, sys_kwp,
                    inv_ac, tr_kva, ann_prod,
                    raw_capex_usd, discounted_usd, discounted_tl, payback,
                    json.dumps(req_payload, ensure_ascii=False),
                    json.dumps(compact_summary, ensure_ascii=False),
                    now,
                    project_id,
                ),
            )
            saved_row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            action_tag = "PROJECT_UPDATE"
        else:
            max_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM projects").fetchone()[0]
            p_code = f"GES-2026-{max_id + 1:03d}"
            cur = conn.execute(
                """
                INSERT INTO projects (
                    project_code, title, customer_name, city, parcel_label,
                    installation_type, status, discount_pct, notes,
                    gross_area_m2, panel_count, panel_watt_p, system_kwp,
                    inverter_kw_ac, transformer_kva, annual_production_kwh,
                    base_capex_usd, capex_usd, capex_tl, payback_years,
                    request_payload_json, result_summary_json,
                    owner_user_id, owner_name, owner_role, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p_code, title, customer, city, parcel_label,
                    inst_type, status, discount_pct, notes,
                    gross_area, panel_count, panel_watt, sys_kwp,
                    inv_ac, tr_kva, ann_prod,
                    raw_capex_usd, discounted_usd, discounted_tl, payback,
                    json.dumps(req_payload, ensure_ascii=False),
                    json.dumps(compact_summary, ensure_ascii=False),
                    actor["id"], actor["full_name"], actor["role"], now, now,
                ),
            )
            saved_row = conn.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone()
            action_tag = "PROJECT_CREATE"
            if status == "pending_approval" or notes:
                init_msg = notes or "3D Stüdyodan teklif oluşturuldu ve Admin onayına sunuldu."
                dec_tag = "request_approval" if status == "pending_approval" else ""
                conn.execute(
                    """
                    INSERT INTO project_messages (
                        project_id, user_id, sender_name, sender_role, message, decision_tag, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cur.lastrowid, actor["id"], actor["full_name"], actor["role"], init_msg, dec_tag, now),
                )

        saved = _project_row_to_dict(saved_row, include_blobs=True)

    log_audit(
        actor,
        action_tag,
        f"{saved['project_code']} — {saved['title']} ({saved['system_kwp']:.2f} kWp, ${saved['capex_usd']:,.0f}, durum={status})",
    )
    return saved


def update_project_meta(
    project_id: int,
    status: Optional[str],
    discount_pct: Optional[float],
    notes: Optional[str],
    title: Optional[str],
    actor: dict[str, Any],
) -> dict[str, Any]:
    """Quick CRM update for status, sales discount, title, or notes from the portal."""
    init_saas_db()
    settings = get_company_settings()
    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise ValueError("Proje bulunamadı.")

        next_status = status if (status in VALID_PROJECT_STATUSES) else row["status"]
        if next_status == "approved" and row["status"] != "approved" and actor["role"] != "admin":
            raise ValueError(
                "Projeyi 'Onaylandı' durumuna yalnızca Sistem Yöneticisi (Admin) getirebilir. "
                "Lütfen projeyi 'Admin Onayı Bekliyor' olarak onaya gönderin."
            )
        next_disc = float(discount_pct) if discount_pct is not None else float(row["discount_pct"])
        if next_disc < 0.0:
            next_disc = 0.0
        if actor["role"] == "sales" and next_disc > float(settings["sales_max_discount_pct"]):
            raise ValueError(
                f"Satış temsilcisi en fazla %{settings['sales_max_discount_pct']} indirim tanımlayabilir."
            )
        if next_disc > 40.0:
            raise ValueError("İndirim oranı %40'ı aşamaz.")

        next_notes = notes.strip() if notes is not None else row["notes"]
        next_title = title.strip() if (title and title.strip()) else row["title"]

        base_usd = float(row["base_capex_usd"] or row["capex_usd"])
        new_usd = round(base_usd * (1.0 - next_disc / 100.0), 2)
        rate = float(settings["usd_try_rate"])
        new_tl = round(new_usd * rate, 2)
        old_tl = float(row["capex_tl"]) or 1.0
        old_pb = float(row["payback_years"])
        new_pb = round(old_pb * (new_tl / old_tl), 2) if old_pb > 0 and old_tl > 0 else old_pb

        conn.execute(
            """
            UPDATE projects SET
                title = ?, status = ?, discount_pct = ?, notes = ?,
                capex_usd = ?, capex_tl = ?, payback_years = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_title, next_status, next_disc, next_notes, new_usd, new_tl, new_pb, _now_iso(), project_id),
        )
        updated = _project_row_to_dict(
            conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone(),
            include_blobs=False,
        )

    log_audit(
        actor,
        "PROJECT_STATUS",
        f"{updated['project_code']} güncellendi (durum={next_status}, indirim=%{next_disc:.1f}).",
    )
    return updated


def delete_project(project_id: int, actor: dict[str, Any]) -> None:
    init_saas_db()
    with _db_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise ValueError("Silinecek proje bulunamadı.")
        if actor["role"] == "sales" and row["owner_user_id"] != actor["id"]:
            raise ValueError("Satış temsilcileri yalnızca kendi oluşturdukları taslakları silebilir.")
        code = row["project_code"]
        title = row["title"]
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    log_audit(actor, "PROJECT_DELETE", f"{code} — {title} arşivden silindi.")


def get_dashboard_metrics() -> dict[str, Any]:
    init_saas_db()
    with _db_conn() as conn:
        proj_rows = conn.execute("SELECT status, system_kwp, capex_usd FROM projects").fetchall()
        active_users = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]

    total_projects = len(proj_rows)
    total_kwp = round(sum(float(r["system_kwp"]) for r in proj_rows), 2)
    pipeline_usd = round(sum(float(r["capex_usd"]) for r in proj_rows if r["status"] != "rejected"), 2)
    approved_usd = round(sum(float(r["capex_usd"]) for r in proj_rows if r["status"] == "approved"), 2)
    approved_count = sum(1 for r in proj_rows if r["status"] == "approved")
    pending_approval_count = sum(1 for r in proj_rows if r["status"] == "pending_approval")
    by_status = {st: sum(1 for r in proj_rows if r["status"] == st) for st in VALID_PROJECT_STATUSES}

    return {
        "total_projects": total_projects,
        "total_mwp": round(total_kwp / 1000.0, 2),
        "total_kwp": total_kwp,
        "pipeline_usd": pipeline_usd,
        "approved_usd": approved_usd,
        "approved_count": approved_count,
        "pending_approval_count": pending_approval_count,
        "active_users": active_users,
        "by_status": by_status,
    }


# ── Project Internal Messaging & Approval Thread ─────────────────────────────

DECISION_LABELS_TR = {
    "": "",
    "request_approval": "Admin Onayı İstendi",
    "approve": "Admin Tarafından Onaylandı",
    "revision": "Revizyon / Düzeltme İstendi",
}


def list_project_messages(project_id: int) -> list[dict[str, Any]]:
    init_saas_db()
    with _db_conn() as conn:
        exists = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not exists:
            raise ValueError("Proje bulunamadı.")
        rows = conn.execute(
            "SELECT * FROM project_messages WHERE project_id = ? ORDER BY id ASC",
            (project_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["sender_role_label"] = ROLE_LABELS_TR.get(d["sender_role"], d["sender_role"])
            d["decision_label"] = DECISION_LABELS_TR.get(d.get("decision_tag", ""), "")
            out.append(d)
        return out


def add_project_message(
    project_id: int,
    message: str,
    actor: dict[str, Any],
    decision: str = "",
) -> dict[str, Any]:
    """Post a message to a project's internal thread and optionally trigger an approval workflow transition."""
    init_saas_db()
    clean_msg = (message or "").strip()
    clean_dec = (decision or "").strip()
    if clean_dec not in ("", "request_approval", "approve", "revision"):
        raise ValueError("Geçersiz onay aksiyonu.")

    if clean_dec in ("approve", "revision") and actor["role"] != "admin":
        raise ValueError("Yalnızca Sistem Yöneticisi (Admin) resmi onay veya revizyon kararı verebilir.")

    if not clean_msg:
        if clean_dec == "request_approval":
            clean_msg = "Teklif kontrol edildi, Admin onayınıza sunulmuştur."
        elif clean_dec == "approve":
            clean_msg = "Teklif ve teknik parametreler incelendi, onaylanmıştır."
        elif clean_dec == "revision":
            clean_msg = "Teklif üzerinde revizyon yapılması rica olunur."
        else:
            raise ValueError("Mesaj metni boş bırakılamaz.")

    now = _now_iso()
    new_status: Optional[str] = None
    if clean_dec == "request_approval":
        new_status = "pending_approval"
    elif clean_dec == "approve":
        new_status = "approved"
    elif clean_dec == "revision":
        new_status = "engineering_review"

    with _db_conn() as conn:
        proj_row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj_row:
            raise ValueError("Proje bulunamadı.")

        cur = conn.execute(
            """
            INSERT INTO project_messages (
                project_id, user_id, sender_name, sender_role, message, decision_tag, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, actor["id"], actor["full_name"], actor["role"], clean_msg, clean_dec, now),
        )
        msg_row = dict(
            conn.execute("SELECT * FROM project_messages WHERE id = ?", (cur.lastrowid,)).fetchone()
        )
        msg_row["sender_role_label"] = ROLE_LABELS_TR.get(msg_row["sender_role"], msg_row["sender_role"])
        msg_row["decision_label"] = DECISION_LABELS_TR.get(clean_dec, "")

        if new_status:
            conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now, project_id),
            )
        else:
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))

        updated_proj = _project_row_to_dict(
            conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone(),
            include_blobs=False,
        )

    audit_action = {
        "request_approval": "APPROVAL_REQUEST",
        "approve": "ADMIN_APPROVE",
        "revision": "ADMIN_REVISION",
    }.get(clean_dec, "PROJECT_MESSAGE")
    log_audit(
        actor,
        audit_action,
        f"{updated_proj['project_code']} — {clean_msg[:110]}",
    )
    return {
        "message": msg_row,
        "project": updated_proj,
        "items": list_project_messages(project_id),
    }
