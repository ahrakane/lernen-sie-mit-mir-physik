#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Lernen Sie mit mir Physik
منصة تعليمية خاصة للدروس عن بعد، إدارة التلاميذ، الأفواج، المكتبة، الامتحانات، الروابط، والسبورة.
Designed for: Dr.Cheddad Abdelkader
"""

from __future__ import annotations

import base64
import csv
import html
import io
import json
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

APP_NAME = "Lernen Sie mit mir Physik"
DESIGNER = "Dr.Cheddad Abdelkader"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = DATA_DIR / "school.db"
SECRET_FILE = DATA_DIR / ".secret_key"
ALLOWED_UPLOAD_EXTENSIONS = {
    "pdf", "txt", "md", "html", "htm", "doc", "docx", "ppt", "pptx", "xls", "xlsx",
    "png", "jpg", "jpeg", "gif", "webp", "svg",
    "mp3", "wav", "ogg", "m4a", "mp4", "webm", "mov", "avi",
    "zip", "rar", "7z"
}

DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_compact() -> str:
    return datetime.now().strftime("%Y%m%d")


def get_secret_key() -> str:
    env_secret = os.environ.get("SECRET_KEY", "").strip()
    if env_secret and env_secret != "change-this-long-random-secret":
        return env_secret
    if SECRET_FILE.exists():
        return SECRET_FILE.read_text(encoding="utf-8").strip()
    secret = secrets.token_urlsafe(48)
    SECRET_FILE.write_text(secret, encoding="utf-8")
    return secret


app = Flask(__name__)
app.config.update(
    SECRET_KEY=get_secret_key(),
    MAX_CONTENT_LENGTH=250 * 1024 * 1024,  # 250 MB for videos/PDFs; adjust in production.
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def execute(sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
    with get_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        conn.commit()
        return cur


def query(sql: str, params: Iterable[Any] = ()) -> List[sqlite3.Row]:
    with get_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        return list(cur.fetchall())


def query_one(sql: str, params: Iterable[Any] = ()) -> Optional[sqlite3.Row]:
    with get_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        return cur.fetchone()


def init_db() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    UPLOAD_DIR.mkdir(exist_ok=True)
    schema = """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        phone TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        status TEXT NOT NULL DEFAULT 'pending',
        notes TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        approved_at TEXT DEFAULT '',
        last_login_at TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS levels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        level_id INTEGER,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY(level_id) REFERENCES levels(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS group_members (
        user_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY(user_id, group_id),
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        visibility TEXT NOT NULL DEFAULT 'approved',
        level_id INTEGER,
        group_id INTEGER,
        pinned INTEGER NOT NULL DEFAULT 0,
        created_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY(level_id) REFERENCES levels(id) ON DELETE SET NULL,
        FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE SET NULL,
        FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS live_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        session_type TEXT DEFAULT 'Zoom/Meet',
        link TEXT NOT NULL,
        starts_at TEXT DEFAULT '',
        level_id INTEGER,
        group_id INTEGER,
        is_published INTEGER NOT NULL DEFAULT 1,
        created_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY(level_id) REFERENCES levels(id) ON DELETE SET NULL,
        FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE SET NULL,
        FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        kind TEXT NOT NULL DEFAULT 'file',
        url TEXT DEFAULT '',
        file_path TEXT DEFAULT '',
        original_name TEXT DEFAULT '',
        mime_type TEXT DEFAULT '',
        level_id INTEGER,
        group_id INTEGER,
        tags TEXT DEFAULT '',
        created_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY(level_id) REFERENCES levels(id) ON DELETE SET NULL,
        FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE SET NULL,
        FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        tags TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS terms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        term TEXT NOT NULL,
        translation TEXT DEFAULT '',
        explanation TEXT DEFAULT '',
        language TEXT DEFAULT '',
        source TEXT DEFAULT '',
        tags TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        duration_minutes INTEGER DEFAULT 30,
        starts_at TEXT DEFAULT '',
        ends_at TEXT DEFAULT '',
        level_id INTEGER,
        group_id INTEGER,
        is_published INTEGER NOT NULL DEFAULT 0,
        created_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY(level_id) REFERENCES levels(id) ON DELETE SET NULL,
        FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE SET NULL,
        FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        prompt TEXT NOT NULL,
        qtype TEXT NOT NULL DEFAULT 'mcq',
        options_json TEXT DEFAULT '[]',
        correct_answer TEXT DEFAULT '',
        points REAL NOT NULL DEFAULT 1,
        position INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        started_at TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        answers_json TEXT NOT NULL,
        score REAL NOT NULL DEFAULT 0,
        total_points REAL NOT NULL DEFAULT 0,
        graded INTEGER NOT NULL DEFAULT 0,
        feedback TEXT DEFAULT '',
        FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """
    with get_conn() as conn:
        conn.executescript(schema)
        conn.commit()
    seed_defaults()
    ensure_admin_user()


def seed_defaults() -> None:
    defaults = {
        "platform_name": APP_NAME,
        "platform_subtitle": "مدرستك الافتراضية لفهم الفيزياء بعمق، تنظيم الدروس، وحفظ المعرفة.",
        "teacher_name": DESIGNER,
        "teacher_title": "دكتور في الفيزياء النظرية ومدرس فيزياء",
        "teacher_intro": (
            "مرحبا بكم في منصة Lernen Sie mit mir Physik. هذه مدرسة افتراضية خاصة لتعلم الفيزياء "
            "بطريقة منظمة: دروس مباشرة، مكتبة ملفات، سبورة، امتحانات عن بعد، ومتابعة حسب المستوى والفوج."
        ),
        "hero_badge": "منصة فيزياء خاصة بإشراف Dr.Cheddad Abdelkader",
        "news_title": "الجديد في المنصة",
        "news_body": "سيتم هنا عرض آخر الإعلانات، مواعيد الحصص، روابط الدروس، والملفات الجديدة.",
        "phone": "",
        "whatsapp": "",
        "email": "",
        "facebook": "",
        "youtube": "",
        "instagram": "",
        "tiktok": "",
        "telegram": "",
        "address": "",
        "primary_color": "#2563eb",
    }
    with get_conn() as conn:
        for key, value in defaults.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
        conn.execute("INSERT OR IGNORE INTO levels(name, description, created_at) VALUES(?, ?, ?)", ("السنة الأولى", "مستوى افتراضي قابل للتعديل", now_iso()))
        conn.execute("INSERT OR IGNORE INTO levels(name, description, created_at) VALUES(?, ?, ?)", ("السنة الثانية", "مستوى افتراضي قابل للتعديل", now_iso()))
        conn.execute("INSERT OR IGNORE INTO levels(name, description, created_at) VALUES(?, ?, ?)", ("البكالوريا", "مستوى افتراضي قابل للتعديل", now_iso()))
        conn.commit()


def ensure_admin_user() -> None:
    admin_exists = query_one("SELECT id FROM users WHERE role='admin' LIMIT 1")
    if admin_exists:
        return
    admin_email = os.environ.get("PLATFORM_ADMIN_EMAIL", "admin@lernen.local").strip().lower()
    admin_password = os.environ.get("PLATFORM_ADMIN_PASSWORD", "ChangeMe123!")
    execute(
        """
        INSERT INTO users(full_name, email, phone, password_hash, role, status, notes, created_at, approved_at)
        VALUES(?, ?, '', ?, 'admin', 'approved', ?, ?, ?)
        """,
        (
            DESIGNER,
            admin_email,
            generate_password_hash(admin_password),
            "حساب المدير الأول. غيّر كلمة المرور من صفحة الحساب الشخصي فور التشغيل.",
            now_iso(),
            now_iso(),
        ),
    )


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def get_settings() -> Dict[str, str]:
    rows = query("SELECT key, value FROM settings")
    return {row["key"]: row["value"] for row in rows}


def set_setting(key: str, value: str) -> None:
    execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def current_user() -> Optional[sqlite3.Row]:
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query_one("SELECT * FROM users WHERE id=?", (user_id,))


def is_admin(user: Optional[sqlite3.Row] = None) -> bool:
    user = user or current_user()
    return bool(user and user["role"] == "admin")


def is_approved(user: Optional[sqlite3.Row] = None) -> bool:
    user = user or current_user()
    return bool(user and (user["status"] == "approved" or user["role"] == "admin"))


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("سجّل الدخول أولا.", "warning")
            return redirect(url_for("login", next=request.path))
        return func(*args, **kwargs)
    return wrapper


def approved_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            flash("سجّل الدخول أولا.", "warning")
            return redirect(url_for("login", next=request.path))
        if not is_approved(user):
            return render_template("pending.html", user=user)
        return func(*args, **kwargs)
    return wrapper


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("login", next=request.path))
        if not is_admin(user):
            abort(403)
        return func(*args, **kwargs)
    return wrapper


def user_group_ids(user_id: int) -> List[int]:
    return [int(r["group_id"]) for r in query("SELECT group_id FROM group_members WHERE user_id=?", (user_id,))]


def user_level_ids(user_id: int) -> List[int]:
    rows = query(
        """
        SELECT DISTINCT g.level_id AS level_id
        FROM group_members gm JOIN groups g ON g.id=gm.group_id
        WHERE gm.user_id=? AND g.level_id IS NOT NULL
        """,
        (user_id,),
    )
    return [int(r["level_id"]) for r in rows if r["level_id"] is not None]


def row_visible(row: sqlite3.Row, user: sqlite3.Row) -> bool:
    if is_admin(user):
        return True
    group_id = row["group_id"] if "group_id" in row.keys() else None
    level_id = row["level_id"] if "level_id" in row.keys() else None
    if group_id and int(group_id) not in user_group_ids(int(user["id"])):
        return False
    if level_id and int(level_id) not in user_level_ids(int(user["id"])):
        return False
    return True


def all_levels() -> List[sqlite3.Row]:
    return query("SELECT * FROM levels ORDER BY name")


def all_groups() -> List[sqlite3.Row]:
    return query(
        """
        SELECT g.*, l.name AS level_name
        FROM groups g LEFT JOIN levels l ON l.id=g.level_id
        ORDER BY COALESCE(l.name, ''), g.name
        """
    )


def allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_UPLOAD_EXTENSIONS


def save_upload(file_storage) -> Tuple[str, str, str]:
    if not file_storage or not file_storage.filename:
        return "", "", ""
    original = file_storage.filename
    if not allowed_file(original):
        raise ValueError("نوع الملف غير مسموح. استعمل PDF، صور، صوت، فيديو، ملفات Office، TXT/Markdown/HTML أو ZIP.")
    safe = secure_filename(original)
    folder = UPLOAD_DIR / today_compact()
    folder.mkdir(exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{safe}"
    dest = folder / unique_name
    file_storage.save(dest)
    rel_path = str(dest.relative_to(BASE_DIR)).replace("\\", "/")
    mime = file_storage.mimetype or "application/octet-stream"
    return rel_path, original, mime


def youtube_id(url: str) -> str:
    url = (url or "").strip()
    patterns = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([A-Za-z0-9_-]{6,})",
        r"youtube\.com/shorts/([A-Za-z0-9_-]{6,})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return ""


def classify_url(url: str) -> str:
    u = (url or "").lower()
    if youtube_id(u):
        return "youtube"
    if "zoom.us" in u:
        return "zoom"
    if "meet.google.com" in u:
        return "meet"
    return "link"


def normalize_answer(text: str) -> str:
    text = (text or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    return text


def parse_questions(raw: str) -> List[Dict[str, Any]]:
    """
    صيغة بسيطة:
    Q: نص السؤال
    A) اختيار
    B) اختيار
    ANSWER: A
    POINTS: 1
    ---
    Q: سؤال مقالي
    TYPE: text
    POINTS: 5
    """
    blocks = re.split(r"\n\s*---+\s*\n", (raw or "").strip())
    questions: List[Dict[str, Any]] = []
    for pos, block in enumerate(blocks, start=1):
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        prompt_lines: List[str] = []
        options: List[Dict[str, str]] = []
        correct = ""
        qtype = "mcq"
        points = 1.0
        reading_prompt = False
        for line in lines:
            stripped = line.strip()
            if stripped.upper().startswith("Q:") or stripped.startswith("س:"):
                prompt_lines.append(stripped.split(":", 1)[1].strip())
                reading_prompt = True
            elif re.match(r"^[A-Ha-h][\)\.\-]\s+", stripped):
                label = stripped[0].upper()
                text = stripped[2:].strip()
                options.append({"label": label, "text": text})
                qtype = "mcq"
                reading_prompt = False
            elif stripped.upper().startswith("ANSWER:") or stripped.startswith("الإجابة:"):
                correct = stripped.split(":", 1)[1].strip()
                reading_prompt = False
            elif stripped.upper().startswith("TYPE:") or stripped.startswith("النوع:"):
                qtype = stripped.split(":", 1)[1].strip().lower()
                if qtype in {"essay", "text", "written", "مقالي", "كتابي"}:
                    qtype = "text"
                else:
                    qtype = "mcq"
                reading_prompt = False
            elif stripped.upper().startswith("POINTS:") or stripped.startswith("النقاط:"):
                try:
                    points = float(stripped.split(":", 1)[1].strip())
                except ValueError:
                    points = 1.0
                reading_prompt = False
            elif reading_prompt:
                prompt_lines.append(stripped)
        prompt = "\n".join(prompt_lines).strip()
        if prompt:
            if not options and qtype != "text":
                qtype = "text"
            questions.append({
                "prompt": prompt,
                "qtype": qtype,
                "options": options,
                "correct_answer": correct,
                "points": points,
                "position": pos,
            })
    return questions


# ---------------------------------------------------------------------------
# Rich text rendering: ChatGPT/Markdown-ish + LaTeX-ish
# ---------------------------------------------------------------------------

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ",
    "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ", "omega": "ω", "Omega": "Ω",
    "Delta": "Δ", "phi": "φ", "varphi": "φ", "psi": "ψ", "tau": "τ",
}
SYMBOLS = {
    "leq": "≤", "geq": "≥", "neq": "≠", "approx": "≈", "times": "×", "cdot": "·", "pm": "±",
    "infty": "∞", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒", "Leftarrow": "⇐",
    "nabla": "∇", "partial": "∂", "int": "∫", "sum": "∑", "prod": "∏",
}
SUPERS = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
SUBS = str.maketrans("0123456789+-=()n", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₙ")


def latex_to_readable(text: str) -> str:
    text = text or ""
    # Remove common math delimiters while keeping content.
    text = text.replace("$$", "").replace("\\[", "").replace("\\]", "").replace("\\(", "").replace("\\)", "")
    text = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1) / (\2)", text)
    text = re.sub(r"\\dfrac\{([^{}]+)\}\{([^{}]+)\}", r"(\1) / (\2)", text)
    text = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", text)
    text = re.sub(r"([A-Za-z0-9\)\]])\^\{([^{}]+)\}", lambda m: m.group(1) + str(m.group(2)).translate(SUPERS), text)
    text = re.sub(r"([A-Za-z0-9\)\]])\^([0-9n+-])", lambda m: m.group(1) + m.group(2).translate(SUPERS), text)
    text = re.sub(r"([A-Za-z\)\]])_\{([^{}]+)\}", lambda m: m.group(1) + str(m.group(2)).translate(SUBS), text)
    text = re.sub(r"([A-Za-z\)\]])_([0-9n+-])", lambda m: m.group(1) + m.group(2).translate(SUBS), text)
    for name, char in {**GREEK, **SYMBOLS}.items():
        text = text.replace("\\" + name, char)
    text = text.replace("\\mathrm", "").replace("\\text", "")
    text = text.replace("{", "").replace("}", "")
    return text


def inline_md(text: str) -> str:
    text = html.escape(latex_to_readable(text))
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"<a href=\"\2\" target=\"_blank\" rel=\"noopener\">\1</a>", text)
    return text


def richtext(value: str) -> Markup:
    raw = value or ""
    lines = raw.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    in_code = False
    code_lines: List[str] = []
    in_ul = False
    in_ol = False
    i = 0

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            if in_code:
                out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
                code_lines = []
                in_code = False
            else:
                close_lists()
                in_code = True
            i += 1
            continue
        if in_code:
            code_lines.append(line)
            i += 1
            continue
        if not stripped:
            close_lists()
            i += 1
            continue
        if stripped.startswith("#"):
            close_lists()
            level = min(3, len(stripped) - len(stripped.lstrip("#")))
            text = stripped[level:].strip()
            out.append(f"<h{level}>{inline_md(text)}</h{level}>")
            i += 1
            continue
        # Markdown table: header | header, separator |---|
        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", lines[i + 1]):
            close_lists()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and "|" in lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<div class='table-wrap'><table class='rich-table'><thead><tr>" + "".join(f"<th>{inline_md(h)}</th>" for h in headers) + "</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{inline_md(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table></div>")
            continue
        if stripped.startswith(">"):
            close_lists()
            out.append("<blockquote>" + inline_md(stripped[1:].strip()) + "</blockquote>")
            i += 1
            continue
        m_task = re.match(r"^- \[( |x|X)\]\s+(.*)$", stripped)
        if m_task:
            if not in_ul:
                close_lists(); out.append("<ul class='task-list'>"); in_ul = True
            checked = "checked" if m_task.group(1).lower() == "x" else ""
            out.append(f"<li><input type='checkbox' disabled {checked}> {inline_md(m_task.group(2))}</li>")
            i += 1
            continue
        m_ul = re.match(r"^[-*+]\s+(.*)$", stripped)
        if m_ul:
            if not in_ul:
                close_lists(); out.append("<ul>"); in_ul = True
            out.append("<li>" + inline_md(m_ul.group(1)) + "</li>")
            i += 1
            continue
        m_ol = re.match(r"^\d+[\.)]\s+(.*)$", stripped)
        if m_ol:
            if not in_ol:
                close_lists(); out.append("<ol>"); in_ol = True
            out.append("<li>" + inline_md(m_ol.group(1)) + "</li>")
            i += 1
            continue
        close_lists()
        out.append("<p>" + inline_md(stripped) + "</p>")
        i += 1
    close_lists()
    if in_code:
        out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
    return Markup("\n".join(out))


@app.template_filter("richtext")
def richtext_filter(value: str) -> Markup:
    return richtext(value)


@app.template_filter("dt")
def dt_filter(value: str) -> str:
    if not value:
        return "غير محدد"
    return str(value).replace("T", " ")


@app.template_filter("basename")
def basename_filter(value: str) -> str:
    return os.path.basename(value or "")


@app.context_processor
def inject_globals() -> Dict[str, Any]:
    return {
        "app_name": APP_NAME,
        "designer": DESIGNER,
        "settings": get_settings(),
        "current_user": current_user(),
        "is_admin": is_admin,
        "is_approved": is_approved,
        "youtube_id": youtube_id,
        "classify_url": classify_url,
    }


# ---------------------------------------------------------------------------
# Routes: public/auth
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    public_announcements = query(
        """
        SELECT a.*, u.full_name AS author_name
        FROM announcements a LEFT JOIN users u ON u.id=a.created_by
        WHERE a.visibility IN ('public', 'approved')
        ORDER BY a.pinned DESC, a.created_at DESC
        LIMIT 6
        """
    )
    featured_sessions = query(
        """
        SELECT * FROM live_sessions
        WHERE is_published=1
        ORDER BY starts_at DESC, created_at DESC
        LIMIT 4
        """
    )
    return render_template("index.html", announcements=public_announcements, featured_sessions=featured_sessions)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        if not full_name or not email or len(password) < 6:
            flash("اكتب الاسم والبريد وكلمة مرور من 6 أحرف على الأقل.", "danger")
            return redirect(url_for("register"))
        try:
            execute(
                """
                INSERT INTO users(full_name, email, phone, password_hash, role, status, created_at)
                VALUES(?, ?, ?, ?, 'student', 'pending', ?)
                """,
                (full_name, email, phone, generate_password_hash(password), now_iso()),
            )
            flash("تم إنشاء الحساب. انتظر موافقة الأستاذ حتى تدخل إلى المنصة.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("هذا البريد مسجل من قبل.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query_one("SELECT * FROM users WHERE email=?", (email,))
        if not user or not check_password_hash(user["password_hash"], password):
            flash("البريد أو كلمة المرور غير صحيحة.", "danger")
            return redirect(url_for("login"))
        session.clear()
        session["user_id"] = int(user["id"])
        execute("UPDATE users SET last_login_at=? WHERE id=?", (now_iso(), user["id"]))
        flash("مرحبا بك في المنصة.", "success")
        return redirect(request.args.get("next") or url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("تم تسجيل الخروج.", "info")
    return redirect(url_for("index"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        if not full_name:
            flash("الاسم لا يمكن أن يكون فارغا.", "danger")
        elif password:
            if len(password) < 8:
                flash("كلمة المرور الجديدة يجب أن تكون 8 أحرف على الأقل.", "danger")
            else:
                execute("UPDATE users SET full_name=?, phone=?, password_hash=? WHERE id=?", (full_name, phone, generate_password_hash(password), user["id"]))
                flash("تم تحديث الحساب وكلمة المرور.", "success")
        else:
            execute("UPDATE users SET full_name=?, phone=? WHERE id=?", (full_name, phone, user["id"]))
            flash("تم تحديث الحساب.", "success")
        return redirect(url_for("profile"))
    return render_template("profile.html", user=user)


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    if not is_approved(user):
        return render_template("pending.html", user=user)
    if is_admin(user):
        stats = {
            "students": query_one("SELECT COUNT(*) AS c FROM users WHERE role='student'")["c"],
            "pending": query_one("SELECT COUNT(*) AS c FROM users WHERE status='pending'")["c"],
            "groups": query_one("SELECT COUNT(*) AS c FROM groups")["c"],
            "sessions": query_one("SELECT COUNT(*) AS c FROM live_sessions")["c"],
            "materials": query_one("SELECT COUNT(*) AS c FROM materials")["c"],
            "exams": query_one("SELECT COUNT(*) AS c FROM exams")["c"],
        }
    else:
        stats = {
            "my_groups": len(user_group_ids(user["id"])),
            "sessions": len(visible_rows("live_sessions", user, "is_published=1")),
            "materials": len(visible_rows("materials", user, "1=1")),
            "exams": len(visible_rows("exams", user, "is_published=1")),
        }
    announcements = visible_rows("announcements", user, "visibility!='public' OR visibility='public'", order="pinned DESC, created_at DESC", limit=5)
    sessions_rows = visible_rows("live_sessions", user, "is_published=1", order="starts_at DESC, created_at DESC", limit=5)
    materials_rows = visible_rows("materials", user, "1=1", order="created_at DESC", limit=5)
    return render_template("dashboard.html", stats=stats, announcements=announcements, sessions_rows=sessions_rows, materials_rows=materials_rows)


def visible_rows(table: str, user: sqlite3.Row, where: str = "1=1", order: str = "created_at DESC", limit: Optional[int] = None) -> List[sqlite3.Row]:
    if table not in {"announcements", "live_sessions", "materials", "exams"}:
        raise ValueError("unsupported table")
    sql = f"SELECT * FROM {table} WHERE {where} ORDER BY {order}"
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = query(sql)
    return [r for r in rows if row_visible(r, user)]


# ---------------------------------------------------------------------------
# Admin: settings/users/groups
# ---------------------------------------------------------------------------

@app.route("/admin/settings", methods=["GET", "POST"])
@admin_required
def admin_settings():
    keys = [
        "platform_name", "platform_subtitle", "teacher_name", "teacher_title", "teacher_intro", "hero_badge",
        "news_title", "news_body", "phone", "whatsapp", "email", "facebook", "youtube", "instagram", "tiktok", "telegram", "address", "primary_color",
    ]
    if request.method == "POST":
        for key in keys:
            set_setting(key, request.form.get(key, "").strip())
        flash("تم حفظ إعدادات المنصة وبيانات التواصل.", "success")
        return redirect(url_for("admin_settings"))
    return render_template("admin_settings.html", keys=keys)


@app.route("/admin/users", methods=["GET", "POST"])
@admin_required
def admin_users():
    if request.method == "POST":
        action = request.form.get("action", "")
        user_id = int(request.form.get("user_id", "0") or 0)
        if user_id == session.get("user_id") and action in {"delete", "suspend", "make_student"}:
            flash("لا يمكنك تعطيل أو حذف حسابك الحالي.", "danger")
            return redirect(url_for("admin_users"))
        if action == "approve":
            execute("UPDATE users SET status='approved', approved_at=? WHERE id=?", (now_iso(), user_id))
            flash("تم قبول التلميذ.", "success")
        elif action == "suspend":
            execute("UPDATE users SET status='suspended' WHERE id=?", (user_id,))
            flash("تم توقيف الحساب.", "warning")
        elif action == "pending":
            execute("UPDATE users SET status='pending' WHERE id=?", (user_id,))
            flash("تم إرجاع الحساب إلى الانتظار.", "info")
        elif action == "make_admin":
            execute("UPDATE users SET role='admin', status='approved' WHERE id=?", (user_id,))
            flash("تم تحويل الحساب إلى مدير.", "success")
        elif action == "make_student":
            execute("UPDATE users SET role='student' WHERE id=?", (user_id,))
            flash("تم تحويل الحساب إلى تلميذ.", "info")
        elif action == "delete":
            execute("DELETE FROM users WHERE id=?", (user_id,))
            flash("تم حذف الحساب.", "danger")
        elif action == "groups":
            group_ids = request.form.getlist("group_ids")
            with get_conn() as conn:
                conn.execute("DELETE FROM group_members WHERE user_id=?", (user_id,))
                for gid in group_ids:
                    conn.execute("INSERT OR IGNORE INTO group_members(user_id, group_id, created_at) VALUES(?, ?, ?)", (user_id, int(gid), now_iso()))
                conn.commit()
            flash("تم تحديث أفواج التلميذ.", "success")
        return redirect(url_for("admin_users"))
    users = query("SELECT * FROM users ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END, created_at DESC")
    memberships = query("SELECT user_id, group_id FROM group_members")
    member_map: Dict[int, List[int]] = {}
    for row in memberships:
        member_map.setdefault(int(row["user_id"]), []).append(int(row["group_id"]))
    return render_template("admin_users.html", users=users, groups=all_groups(), member_map=member_map)


@app.route("/admin/groups", methods=["GET", "POST"])
@admin_required
def admin_groups():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "level":
            name = request.form.get("level_name", "").strip()
            desc = request.form.get("level_description", "").strip()
            if name:
                try:
                    execute("INSERT INTO levels(name, description, created_at) VALUES(?, ?, ?)", (name, desc, now_iso()))
                    flash("تم إضافة المستوى.", "success")
                except sqlite3.IntegrityError:
                    flash("هذا المستوى موجود مسبقا.", "danger")
        elif action == "group":
            name = request.form.get("group_name", "").strip()
            desc = request.form.get("group_description", "").strip()
            level_id = request.form.get("level_id") or None
            if name:
                execute("INSERT INTO groups(level_id, name, description, created_at) VALUES(?, ?, ?, ?)", (level_id, name, desc, now_iso()))
                flash("تم إضافة الفوج.", "success")
        elif action == "delete_group":
            execute("DELETE FROM groups WHERE id=?", (int(request.form.get("group_id", "0")),))
            flash("تم حذف الفوج.", "warning")
        elif action == "delete_level":
            execute("DELETE FROM levels WHERE id=?", (int(request.form.get("level_id", "0")),))
            flash("تم حذف المستوى.", "warning")
        return redirect(url_for("admin_groups"))
    return render_template("admin_groups.html", levels=all_levels(), groups=all_groups())


# ---------------------------------------------------------------------------
# Announcements
# ---------------------------------------------------------------------------

@app.route("/announcements", methods=["GET", "POST"])
@login_required
@approved_required
def announcements():
    user = current_user()
    if request.method == "POST" and is_admin(user):
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "").strip()
        visibility = request.form.get("visibility", "approved")
        pinned = 1 if request.form.get("pinned") else 0
        level_id = request.form.get("level_id") or None
        group_id = request.form.get("group_id") or None
        if title and body:
            execute(
                """
                INSERT INTO announcements(title, body, visibility, level_id, group_id, pinned, created_by, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, body, visibility, level_id, group_id, pinned, user["id"], now_iso()),
            )
            flash("تم نشر الإعلان.", "success")
        return redirect(url_for("announcements"))
    rows = visible_rows("announcements", user, "1=1", order="pinned DESC, created_at DESC")
    return render_template("announcements.html", rows=rows, levels=all_levels(), groups=all_groups())


@app.route("/announcements/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_announcement(item_id: int):
    execute("DELETE FROM announcements WHERE id=?", (item_id,))
    flash("تم حذف الإعلان.", "warning")
    return redirect(url_for("announcements"))


# ---------------------------------------------------------------------------
# Live sessions
# ---------------------------------------------------------------------------

@app.route("/sessions", methods=["GET", "POST"])
@login_required
@approved_required
def sessions_page():
    user = current_user()
    if request.method == "POST" and is_admin(user):
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        link = request.form.get("link", "").strip()
        starts_at = request.form.get("starts_at", "").strip()
        session_type = request.form.get("session_type", "Zoom/Meet").strip()
        level_id = request.form.get("level_id") or None
        group_id = request.form.get("group_id") or None
        is_published = 1 if request.form.get("is_published") else 0
        if title and link:
            execute(
                """
                INSERT INTO live_sessions(title, description, session_type, link, starts_at, level_id, group_id, is_published, created_by, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, description, session_type, link, starts_at, level_id, group_id, is_published, user["id"], now_iso()),
            )
            flash("تم إضافة الحصة المباشرة.", "success")
        return redirect(url_for("sessions_page"))
    rows = visible_rows("live_sessions", user, "is_published=1 OR 1=1" if is_admin(user) else "is_published=1", order="starts_at DESC, created_at DESC")
    return render_template("sessions.html", rows=rows, levels=all_levels(), groups=all_groups())


@app.route("/sessions/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_session(item_id: int):
    execute("DELETE FROM live_sessions WHERE id=?", (item_id,))
    flash("تم حذف الحصة.", "warning")
    return redirect(url_for("sessions_page"))


# ---------------------------------------------------------------------------
# Library and reader
# ---------------------------------------------------------------------------

@app.route("/library", methods=["GET", "POST"])
@login_required
@approved_required
def library():
    user = current_user()
    if request.method == "POST" and is_admin(user):
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        url_value = request.form.get("url", "").strip()
        tags = request.form.get("tags", "").strip()
        level_id = request.form.get("level_id") or None
        group_id = request.form.get("group_id") or None
        kind = request.form.get("kind", "file")
        file_path = original_name = mime_type = ""
        uploaded = request.files.get("file")
        try:
            if uploaded and uploaded.filename:
                file_path, original_name, mime_type = save_upload(uploaded)
                ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
                if ext in {"png", "jpg", "jpeg", "gif", "webp", "svg"}:
                    kind = "image"
                elif ext in {"mp3", "wav", "ogg", "m4a"}:
                    kind = "audio"
                elif ext in {"mp4", "webm", "mov", "avi"}:
                    kind = "video"
                elif ext == "pdf":
                    kind = "pdf"
                else:
                    kind = "file"
            elif url_value:
                kind = classify_url(url_value)
            else:
                flash("أضف رابطا أو ملفا.", "warning")
                return redirect(url_for("library"))
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("library"))
        if not title:
            title = original_name or url_value[:60] or "مادة تعليمية"
        execute(
            """
            INSERT INTO materials(title, description, kind, url, file_path, original_name, mime_type, level_id, group_id, tags, created_by, created_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (title, description, kind, url_value, file_path, original_name, mime_type, level_id, group_id, tags, user["id"], now_iso()),
        )
        flash("تمت إضافة المادة إلى المكتبة.", "success")
        return redirect(url_for("library"))
    rows = visible_rows("materials", user, "1=1", order="created_at DESC")
    return render_template("library.html", rows=rows, levels=all_levels(), groups=all_groups())


@app.route("/library/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_material(item_id: int):
    execute("DELETE FROM materials WHERE id=?", (item_id,))
    flash("تم حذف المادة من المكتبة.", "warning")
    return redirect(url_for("library"))


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename: str):
    # Visibility is checked when displaying lists. This endpoint still requires login.
    return send_from_directory(BASE_DIR / "uploads", filename)


@app.route("/reader/<int:item_id>")
@login_required
@approved_required
def reader(item_id: int):
    user = current_user()
    material = query_one("SELECT * FROM materials WHERE id=?", (item_id,))
    if not material or not row_visible(material, user):
        abort(404)
    content = ""
    can_text_render = False
    if material["file_path"]:
        path = BASE_DIR / material["file_path"]
        ext = path.suffix.lower().lstrip(".")
        if ext in {"txt", "md", "html", "htm"} and path.exists():
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = path.read_text(encoding="utf-8", errors="ignore")
            can_text_render = True
    return render_template("reader.html", material=material, content=content, can_text_render=can_text_render)


# ---------------------------------------------------------------------------
# Notes and terms
# ---------------------------------------------------------------------------

@app.route("/notes", methods=["GET", "POST"])
@login_required
@approved_required
def notes():
    user = current_user()
    if request.method == "POST":
        title = request.form.get("title", "").strip() or "ملاحظة بدون عنوان"
        body = request.form.get("body", "").strip()
        tags = request.form.get("tags", "").strip()
        if body:
            execute("INSERT INTO notes(user_id, title, body, tags, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?)", (user["id"], title, body, tags, now_iso(), now_iso()))
            flash("تم حفظ الملاحظة.", "success")
        return redirect(url_for("notes"))
    rows = query("SELECT * FROM notes WHERE user_id=? ORDER BY updated_at DESC", (user["id"],))
    return render_template("notes.html", rows=rows)


@app.route("/notes/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_note(item_id: int):
    user = current_user()
    execute("DELETE FROM notes WHERE id=? AND user_id=?", (item_id, user["id"]))
    flash("تم حذف الملاحظة.", "warning")
    return redirect(url_for("notes"))


@app.route("/terms", methods=["GET", "POST"])
@login_required
@approved_required
def terms():
    user = current_user()
    if request.method == "POST":
        term = request.form.get("term", "").strip()
        translation = request.form.get("translation", "").strip()
        explanation = request.form.get("explanation", "").strip()
        language = request.form.get("language", "").strip()
        source = request.form.get("source", "").strip()
        tags = request.form.get("tags", "").strip()
        if term:
            execute(
                "INSERT INTO terms(user_id, term, translation, explanation, language, source, tags, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (user["id"], term, translation, explanation, language, source, tags, now_iso()),
            )
            flash("تم حفظ المصطلح/الجملة.", "success")
        return redirect(url_for("terms"))
    rows = query("SELECT * FROM terms WHERE user_id=? ORDER BY created_at DESC", (user["id"],))
    return render_template("terms.html", rows=rows)


@app.route("/api/terms", methods=["POST"])
@login_required
def api_add_term():
    user = current_user()
    data = request.get_json(silent=True) or {}
    term = (data.get("term") or "").strip()
    source = (data.get("source") or "").strip()
    if not term:
        return jsonify({"ok": False, "error": "empty"}), 400
    execute(
        "INSERT INTO terms(user_id, term, source, created_at) VALUES(?, ?, ?, ?)",
        (user["id"], term, source, now_iso()),
    )
    return jsonify({"ok": True})


@app.route("/terms/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_term(item_id: int):
    user = current_user()
    execute("DELETE FROM terms WHERE id=? AND user_id=?", (item_id, user["id"]))
    flash("تم حذف المصطلح.", "warning")
    return redirect(url_for("terms"))


# ---------------------------------------------------------------------------
# Whiteboard
# ---------------------------------------------------------------------------

@app.route("/whiteboard")
@login_required
@approved_required
def whiteboard():
    return render_template("whiteboard.html", levels=all_levels(), groups=all_groups())


@app.route("/whiteboard/save", methods=["POST"])
@login_required
@approved_required
def whiteboard_save():
    user = current_user()
    if not is_admin(user):
        return jsonify({"ok": False, "error": "admin only"}), 403
    data = request.get_json(silent=True) or {}
    image_data = data.get("image", "")
    title = (data.get("title") or "سبورة درس").strip()
    group_id = data.get("group_id") or None
    level_id = data.get("level_id") or None
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]
    try:
        raw = base64.b64decode(image_data)
    except Exception:
        return jsonify({"ok": False, "error": "bad image"}), 400
    folder = UPLOAD_DIR / today_compact()
    folder.mkdir(exist_ok=True)
    fname = f"whiteboard_{uuid.uuid4().hex}.png"
    path = folder / fname
    path.write_bytes(raw)
    rel_path = str(path.relative_to(BASE_DIR)).replace("\\", "/")
    execute(
        """
        INSERT INTO materials(title, description, kind, file_path, original_name, mime_type, level_id, group_id, tags, created_by, created_at)
        VALUES(?, ?, 'image', ?, ?, 'image/png', ?, ?, 'سبورة', ?, ?)
        """,
        (title, "حفظ من السبورة التفاعلية", rel_path, fname, level_id, group_id, user["id"], now_iso()),
    )
    return jsonify({"ok": True, "url": url_for("library")})


# ---------------------------------------------------------------------------
# Exams
# ---------------------------------------------------------------------------

@app.route("/exams")
@login_required
@approved_required
def exams():
    user = current_user()
    rows = visible_rows("exams", user, "1=1" if is_admin(user) else "is_published=1", order="created_at DESC")
    submissions = query("SELECT exam_id, COUNT(*) AS c FROM submissions GROUP BY exam_id")
    sub_map = {int(r["exam_id"]): int(r["c"]) for r in submissions}
    return render_template("exams.html", rows=rows, sub_map=sub_map)


@app.route("/exams/new", methods=["GET", "POST"])
@admin_required
def exam_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        duration = int(request.form.get("duration_minutes", "30") or 30)
        starts_at = request.form.get("starts_at", "").strip()
        ends_at = request.form.get("ends_at", "").strip()
        level_id = request.form.get("level_id") or None
        group_id = request.form.get("group_id") or None
        published = 1 if request.form.get("is_published") else 0
        questions_raw = request.form.get("questions_raw", "")
        questions = parse_questions(questions_raw)
        if not title or not questions:
            flash("اكتب عنوان الامتحان والأسئلة بالصيغة المطلوبة.", "danger")
            return redirect(url_for("exam_new"))
        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO exams(title, description, duration_minutes, starts_at, ends_at, level_id, group_id, is_published, created_by, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, description, duration, starts_at, ends_at, level_id, group_id, published, session["user_id"], now_iso()),
            )
            exam_id = cur.lastrowid
            for q in questions:
                conn.execute(
                    """
                    INSERT INTO questions(exam_id, prompt, qtype, options_json, correct_answer, points, position)
                    VALUES(?, ?, ?, ?, ?, ?, ?)
                    """,
                    (exam_id, q["prompt"], q["qtype"], json.dumps(q["options"], ensure_ascii=False), q["correct_answer"], q["points"], q["position"]),
                )
            conn.commit()
        flash("تم إنشاء الامتحان.", "success")
        return redirect(url_for("exams"))
    sample = """Q: ما هي وحدة القوة في النظام الدولي؟
A) نيوتن
B) جول
C) واط
ANSWER: A
POINTS: 1
---
Q: اشرح قانون نيوتن الثاني واكتب صيغته الرياضية.
TYPE: text
POINTS: 5
"""
    return render_template("exam_new.html", levels=all_levels(), groups=all_groups(), sample=sample)


@app.route("/exams/<int:exam_id>/take", methods=["GET", "POST"])
@login_required
@approved_required
def exam_take(exam_id: int):
    user = current_user()
    exam = query_one("SELECT * FROM exams WHERE id=?", (exam_id,))
    if not exam or not row_visible(exam, user) or (not is_admin(user) and not exam["is_published"]):
        abort(404)
    questions = query("SELECT * FROM questions WHERE exam_id=? ORDER BY position, id", (exam_id,))
    if request.method == "POST":
        answers: Dict[str, str] = {}
        score = 0.0
        total = 0.0
        graded = 1
        for q in questions:
            answer = request.form.get(f"q_{q['id']}", "").strip()
            answers[str(q["id"])] = answer
            points = float(q["points"] or 0)
            total += points
            if q["qtype"] == "mcq":
                if normalize_answer(answer) == normalize_answer(q["correct_answer"]):
                    score += points
            else:
                graded = 0
        execute(
            """
            INSERT INTO submissions(exam_id, user_id, started_at, submitted_at, answers_json, score, total_points, graded)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (exam_id, user["id"], request.form.get("started_at") or now_iso(), now_iso(), json.dumps(answers, ensure_ascii=False), score, total, graded),
        )
        flash("تم إرسال الامتحان. الأسئلة الاختيارية تُصحح تلقائيا، والأسئلة المقالية تحتاج مراجعة الأستاذ.", "success")
        return redirect(url_for("exam_result", exam_id=exam_id))
    return render_template("exam_take.html", exam=exam, questions=questions, started_at=now_iso())


@app.route("/exams/<int:exam_id>/result")
@login_required
@approved_required
def exam_result(exam_id: int):
    user = current_user()
    exam = query_one("SELECT * FROM exams WHERE id=?", (exam_id,))
    if not exam:
        abort(404)
    if is_admin(user):
        rows = query(
            """
            SELECT s.*, u.full_name, u.email
            FROM submissions s JOIN users u ON u.id=s.user_id
            WHERE s.exam_id=?
            ORDER BY s.submitted_at DESC
            """,
            (exam_id,),
        )
        return render_template("exam_results_admin.html", exam=exam, rows=rows)
    row = query_one("SELECT * FROM submissions WHERE exam_id=? AND user_id=? ORDER BY submitted_at DESC LIMIT 1", (exam_id, user["id"]))
    return render_template("exam_result.html", exam=exam, row=row)


@app.route("/exams/<int:exam_id>/delete", methods=["POST"])
@admin_required
def exam_delete(exam_id: int):
    execute("DELETE FROM exams WHERE id=?", (exam_id,))
    flash("تم حذف الامتحان.", "warning")
    return redirect(url_for("exams"))


# ---------------------------------------------------------------------------
# Export/backup
# ---------------------------------------------------------------------------

@app.route("/admin/export/students.csv")
@admin_required
def export_students_csv():
    users = query("SELECT id, full_name, email, phone, role, status, created_at, last_login_at FROM users ORDER BY created_at DESC")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "full_name", "email", "phone", "role", "status", "created_at", "last_login_at"])
    for u in users:
        writer.writerow([u["id"], u["full_name"], u["email"], u["phone"], u["role"], u["status"], u["created_at"], u["last_login_at"]])
    return app.response_class(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=students.csv"})


@app.route("/admin/backup.json")
@admin_required
def backup_json():
    tables = ["users", "levels", "groups", "group_members", "settings", "announcements", "live_sessions", "materials", "notes", "terms", "exams", "questions", "submissions"]
    data = {"app": APP_NAME, "exported_at": now_iso(), "tables": {}}
    for t in tables:
        data["tables"][t] = [dict(r) for r in query(f"SELECT * FROM {t}")]
    return app.response_class(json.dumps(data, ensure_ascii=False, indent=2), mimetype="application/json", headers={"Content-Disposition": "attachment; filename=lernen_physik_backup.json"})


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="ليست لديك صلاحية الوصول إلى هذه الصفحة."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="الصفحة غير موجودة أو لا تملك صلاحية رؤيتها."), 404


@app.route("/manifest.webmanifest")
def manifest():
    return send_from_directory(BASE_DIR / "static", "manifest.webmanifest")


@app.route("/sw.js")
def service_worker():
    return send_from_directory(BASE_DIR / "static", "sw.js")


if __name__ == "__main__":
    init_db()
    host = os.environ.get("PLATFORM_HOST", "127.0.0.1")
    port = int(os.environ.get("PLATFORM_PORT", "8080"))
    admin_email = os.environ.get("PLATFORM_ADMIN_EMAIL", "admin@lernen.local")
    admin_password = os.environ.get("PLATFORM_ADMIN_PASSWORD", "ChangeMe123!")
    print("=" * 72)
    print(f"{APP_NAME} - Designed by {DESIGNER}")
    print(f"Open: http://{host if host != '0.0.0.0' else '127.0.0.1'}:{port}")
    print(f"First admin email: {admin_email}")
    print(f"First admin password: {admin_password}")
    print("Change the admin password from Profile after first login.")
    print("=" * 72)
    app.run(host=host, port=port, debug=False, threaded=True)
