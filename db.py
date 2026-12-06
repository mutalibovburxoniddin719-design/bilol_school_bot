"""Ma'lumotlar bazasi: kodlar, ota-onalar, urinishlar.

DATABASE_URL berilsa — PostgreSQL (masalan, bepul Neon), aks holda lokal SQLite fayl.
Bepul hostinglarda (Render va h.k.) disk vaqtinchalik, shuning uchun u yerda Postgres shart.
"""
import secrets
import string
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from config import DATABASE_URL, DB_PATH

IS_PG = bool(DATABASE_URL) and DATABASE_URL.startswith(("postgres://", "postgresql://"))

_ID = "BIGSERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
_BIG = "BIGINT" if IS_PG else "INTEGER"

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS codes (
        code        TEXT PRIMARY KEY,
        created_by  {big} NOT NULL,
        created_at  TEXT NOT NULL,
        max_uses    INTEGER NOT NULL DEFAULT 1,
        used_count  INTEGER NOT NULL DEFAULT 0,
        note        TEXT,
        active      INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS users (
        tg_id          {big} PRIMARY KEY,
        username       TEXT,
        full_name      TEXT NOT NULL,
        child_name     TEXT,
        phone          TEXT,
        code           TEXT NOT NULL REFERENCES codes(code),
        registered_at  TEXT NOT NULL,
        extra_attempts INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS attempts (
        id            {id},
        tg_id         {big} NOT NULL REFERENCES users(tg_id),
        attempt_no    INTEGER NOT NULL,
        started_at    TEXT NOT NULL,
        finished_at   TEXT,
        duration_sec  INTEGER,
        current_q     INTEGER NOT NULL DEFAULT 0,
        score         INTEGER NOT NULL DEFAULT 0,
        total         INTEGER NOT NULL,
        status        TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS answers (
        attempt_id  {big} NOT NULL REFERENCES attempts(id),
        q_index     INTEGER NOT NULL,
        chosen      INTEGER NOT NULL,
        is_correct  INTEGER NOT NULL,
        answered_at TEXT NOT NULL,
        PRIMARY KEY (attempt_id, q_index))""",
    """CREATE TABLE IF NOT EXISTS settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL)""",
]


# ------------------------------------------------------------------ ulanish qatlami
def _pg_sql(sql: str) -> str:
    """'?' belgilarini Postgres uchun $1, $2 ... ga almashtiradi."""
    out, n = [], 0
    for ch in sql:
        if ch == "?":
            n += 1
            out.append(f"${n}")
        else:
            out.append(ch)
    return "".join(out)


def _clean_pg_url(url: str) -> str:
    # asyncpg tushunmaydigan parametrlarni olib tashlaymiz (Neon URL'larida bo'ladi)
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query) if k in ("sslmode",)]
    return urlunsplit(parts._replace(query=urlencode(q)))


class _PgConn:
    def __init__(self, con):
        self.con = con

    async def one(self, sql, *args):
        return await self.con.fetchrow(_pg_sql(sql), *args)

    async def all(self, sql, *args):
        return await self.con.fetch(_pg_sql(sql), *args)

    async def run(self, sql, *args) -> int:
        status = await self.con.execute(_pg_sql(sql), *args)  # masalan "UPDATE 1"
        last = status.split()[-1]
        return int(last) if last.isdigit() else 0


class _LiteConn:
    def __init__(self, con):
        self.con = con

    async def one(self, sql, *args):
        cur = await self.con.execute(sql, args)
        return await cur.fetchone()

    async def all(self, sql, *args):
        cur = await self.con.execute(sql, args)
        return await cur.fetchall()

    async def run(self, sql, *args) -> int:
        cur = await self.con.execute(sql, args)
        return cur.rowcount


_pool = None


@asynccontextmanager
async def tx():
    """Bitta tranzaksiya: hammasi saqlanadi yoki hech narsa."""
    if IS_PG:
        async with _pool.acquire() as con, con.transaction():
            yield _PgConn(con)
    else:
        import aiosqlite
        con = await aiosqlite.connect(DB_PATH)
        con.row_factory = aiosqlite.Row
        try:
            await con.execute("PRAGMA foreign_keys = ON")
            yield _LiteConn(con)
            await con.commit()
        finally:
            await con.close()


async def init_db() -> None:
    global _pool
    if IS_PG and _pool is None:
        import asyncpg
        # statement_cache_size=0 — Neon'ning "pooler" manzili bilan ham ishlashi uchun
        _pool = await asyncpg.create_pool(_clean_pg_url(DATABASE_URL), min_size=0, max_size=5,
                                          statement_cache_size=0, command_timeout=30)
    async with tx() as c:
        for stmt in SCHEMA:
            await c.run(stmt.format(id=_ID, big=_BIG))


async def close_db() -> None:
    if _pool is not None:
        await _pool.close()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


# ------------------------------------------------------------------ kodlar
_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1L")


async def create_code(admin_id: int, max_uses: int = 1, note: str | None = None) -> str:
    async with tx() as c:
        while True:
            code = "BILOL-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))
            if not await c.one("SELECT 1 FROM codes WHERE code = ?", code):
                break
        await c.run("INSERT INTO codes (code, created_by, created_at, max_uses, note) VALUES (?,?,?,?,?)",
                    code, admin_id, now_utc(), max_uses, note)
        return code


async def redeem_code(code: str, consume: bool = True) -> str | None:
    """Kodni tekshiradi (consume=True bo'lsa ishlatadi). Xato bo'lsa sababini qaytaradi."""
    async with tx() as c:
        row = await c.one("SELECT * FROM codes WHERE code = ?", code)
        if not row:
            return "Bunday kod topilmadi."
        if not row["active"]:
            return "Bu kod bekor qilingan."
        if row["used_count"] >= row["max_uses"]:
            return "Bu kod limiti tugagan."
        if consume:
            # shart qayta tekshiriladi — bir vaqtda ikki kishi oxirgi o'rinni ololmaydi
            n = await c.run("UPDATE codes SET used_count = used_count + 1"
                            " WHERE code = ? AND used_count < max_uses AND active = 1", code)
            if n == 0:
                return "Bu kod limiti tugagan."
        return None


async def list_codes(limit: int = 30):
    async with tx() as c:
        return await c.all("SELECT * FROM codes ORDER BY created_at DESC LIMIT ?", limit)


async def deactivate_code(code: str) -> bool:
    async with tx() as c:
        return await c.run("UPDATE codes SET active = 0 WHERE code = ?", code) > 0


# ------------------------------------------------------------------ ota-onalar
async def get_user(tg_id: int):
    async with tx() as c:
        return await c.one("SELECT * FROM users WHERE tg_id = ?", tg_id)


async def register_user(tg_id: int, username: str | None, full_name: str,
                        child_name: str, phone: str, code: str) -> None:
    async with tx() as c:
        await c.run(
            "INSERT INTO users (tg_id, username, full_name, child_name, phone, code, registered_at)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT (tg_id) DO UPDATE SET username = excluded.username, full_name = excluded.full_name,"
            " child_name = excluded.child_name, phone = excluded.phone, code = excluded.code",
            tg_id, username, full_name, child_name, phone, code, now_utc())


async def list_users():
    async with tx() as c:
        return await c.all(
            """SELECT u.tg_id, u.username, u.full_name, u.child_name, u.phone, u.code,
                      u.registered_at, u.extra_attempts,
                      COUNT(a.id) AS attempts_count,
                      MAX(CASE WHEN a.status != 'in_progress' THEN a.score END) AS best_score,
                      MAX(a.started_at) AS last_attempt
               FROM users u LEFT JOIN attempts a ON a.tg_id = u.tg_id
               GROUP BY u.tg_id, u.username, u.full_name, u.child_name, u.phone, u.code,
                        u.registered_at, u.extra_attempts
               ORDER BY u.registered_at DESC""")


async def add_extra_attempts(tg_id: int, n: int) -> bool:
    async with tx() as c:
        return await c.run("UPDATE users SET extra_attempts = extra_attempts + ? WHERE tg_id = ?", n, tg_id) > 0


# ------------------------------------------------------------------ urinishlar
async def count_attempts(tg_id: int) -> int:
    async with tx() as c:
        return (await c.one("SELECT COUNT(*) AS n FROM attempts WHERE tg_id = ?", tg_id))["n"]


async def get_active_attempt(tg_id: int):
    async with tx() as c:
        return await c.one("SELECT * FROM attempts WHERE tg_id = ? AND status = 'in_progress'"
                           " ORDER BY id DESC LIMIT 1", tg_id)


async def start_attempt(tg_id: int, total: int) -> int:
    async with tx() as c:
        n = (await c.one("SELECT COUNT(*) AS n FROM attempts WHERE tg_id = ?", tg_id))["n"]
        row = await c.one("INSERT INTO attempts (tg_id, attempt_no, started_at, total) VALUES (?,?,?,?)"
                          " RETURNING id", tg_id, n + 1, now_utc(), total)
        return row["id"]


async def get_attempt(attempt_id: int):
    async with tx() as c:
        return await c.one("SELECT * FROM attempts WHERE id = ?", attempt_id)


async def save_answer(attempt_id: int, q_index: int, chosen: int, is_correct: bool) -> bool:
    """Javobni saqlaydi. Savol allaqachon javoblangan bo'lsa False."""
    async with tx() as c:
        n = await c.run("UPDATE attempts SET current_q = current_q + 1, score = score + ?"
                        " WHERE id = ? AND current_q = ? AND status = 'in_progress'",
                        1 if is_correct else 0, attempt_id, q_index)
        if n == 0:
            return False
        await c.run("INSERT INTO answers (attempt_id, q_index, chosen, is_correct, answered_at) VALUES (?,?,?,?,?)",
                    attempt_id, q_index, chosen, int(is_correct), now_utc())
        return True


async def finish_attempt(attempt_id: int, status: str = "finished"):
    async with tx() as c:
        row = await c.one("SELECT started_at FROM attempts WHERE id = ?", attempt_id)
        finished = datetime.now(timezone.utc)
        duration = int((finished - parse_dt(row["started_at"])).total_seconds())
        await c.run("UPDATE attempts SET finished_at = ?, duration_sec = ?, status = ?"
                    " WHERE id = ? AND status = 'in_progress'",
                    finished.isoformat(timespec="seconds"), duration, status, attempt_id)
        return await c.one("SELECT * FROM attempts WHERE id = ?", attempt_id)


async def user_attempts(tg_id: int):
    async with tx() as c:
        return await c.all("SELECT * FROM attempts WHERE tg_id = ? ORDER BY id", tg_id)


async def all_attempts(limit: int | None = None):
    sql = """SELECT a.*, u.full_name, u.child_name, u.phone, u.username, u.code
             FROM attempts a JOIN users u ON u.tg_id = a.tg_id ORDER BY a.id DESC"""
    async with tx() as c:
        if limit:
            return await c.all(sql + " LIMIT ?", limit)
        return await c.all(sql)


async def stats():
    queries = {
        "users": "SELECT COUNT(*) AS v FROM users",
        "attempts": "SELECT COUNT(*) AS v FROM attempts",
        "finished": "SELECT COUNT(*) AS v FROM attempts WHERE status != 'in_progress'",
        "active_codes": "SELECT COUNT(*) AS v FROM codes WHERE active = 1 AND used_count < max_uses",
        "avg_duration": "SELECT AVG(duration_sec) AS v FROM attempts WHERE duration_sec IS NOT NULL",
    }
    async with tx() as c:
        return {k: (await c.one(sql))["v"] for k, sql in queries.items()}


# ------------------------------------------------------------------ sozlamalar (test shu yerda)
async def get_setting(key: str) -> str | None:
    async with tx() as c:
        row = await c.one("SELECT value FROM settings WHERE key = ?", key)
        return row["value"] if row else None


async def set_setting(key: str, value: str) -> None:
    async with tx() as c:
        await c.run("INSERT INTO settings (key, value) VALUES (?, ?)"
                    " ON CONFLICT (key) DO UPDATE SET value = excluded.value", key, value)
