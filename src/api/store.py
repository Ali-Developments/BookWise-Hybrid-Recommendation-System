"""Persistent application accounts, sessions, preferences and activity.

Application accounts are strictly separate from Book-Crossing dataset
readers: an account id never identifies a dataset row, plaintext passwords
are never stored (PBKDF2-HMAC-SHA256 with a per-password salt), and raw
session tokens are never stored (only their SHA-256 digest). A dataset
reader id is written to an account only after server-side verification
against the loaded dataset.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3
import threading

PASSWORD_SCHEME = "pbkdf2_sha256"
# Tuned for this machine's measured throughput (~0.4 s per derivation): far
# above legacy 10k costs while keeping login and test latency acceptable.
PASSWORD_ITERATIONS = 150_000
SESSION_DAYS = 30

APP_RATING_MIN = 1
APP_RATING_MAX = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    dataset_reader_id INTEGER
);
CREATE TABLE IF NOT EXISTS sessions (
    token_digest TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    author TEXT,
    title_contains TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);
CREATE TABLE IF NOT EXISTS ratings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
"""


class EmailTaken(Exception):
    """Raised when registration uses an email that already exists."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def legacy_rating_to_stars(value: int) -> int:
    """Map a legacy 1-10 app rating to the current 1-5 star scale.

    The original Book-Crossing dataset keeps its own 1-10 explicit scale and
    implicit 0; this conversion is only for user-entered app ratings that were
    stored before the 1-5 star UI. Mapping is deterministic and preserves order:
    1-2 -> 1, 3-4 -> 2, 5-6 -> 3, 7-8 -> 4, 9-10 -> 5.
    """
    rating = int(value)
    if rating < 1 or rating > 10:
        raise ValueError("Legacy rating must be between 1 and 10.")
    return min(APP_RATING_MAX, max(APP_RATING_MIN, (rating + 1) // 2))


def hash_password(password: str) -> str:
    """Derive a salted PBKDF2-HMAC-SHA256 digest; the plaintext is discarded."""
    if not isinstance(password, str) or not password:
        raise ValueError("A password is required.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"{PASSWORD_SCHEME}${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification against a stored derivation string."""
    if not isinstance(password, str) or not isinstance(stored, str):
        return False
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
        if scheme != PASSWORD_SCHEME:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations),
        )
        return hmac.compare_digest(candidate.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    """Return a 256-bit URL-safe bearer token shown to the client once."""
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class UserStore:
    """Thread-safe SQLite storage for one application instance."""

    def __init__(self, path):
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            self._migrate_legacy_ratings()
            self._conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_iso(_now()),))

    def close(self):
        with self._lock:
            self._conn.close()

    def _migrate_legacy_ratings(self):
        """Convert legacy 1-10 app ratings to 1-5 stars before enforcing schema."""
        row = self._conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'ratings'"
        ).fetchone()
        if row is None:
            return
        sql = row["sql"] or ""
        if "BETWEEN 1 AND 5" in sql:
            return
        if "BETWEEN 1 AND 10" not in sql:
            return
        rows = self._conn.execute("SELECT user_id, isbn, rating, created_at FROM ratings").fetchall()
        self._conn.execute("DROP TABLE ratings")
        self._conn.execute(
            """
            CREATE TABLE ratings (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                isbn TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_id, isbn)
            )
            """
        )
        for item in rows:
            self._conn.execute(
                "INSERT INTO ratings (user_id, isbn, rating, created_at) VALUES (?, ?, ?, ?)",
                (item["user_id"], item["isbn"], legacy_rating_to_stars(item["rating"]), item["created_at"]),
            )

    # ------------------------------------------------------------- accounts
    def create_user(self, full_name: str, email: str, password: str):
        """Insert one account and return its row; raise EmailTaken on conflict."""
        normalized = normalize_email(email)
        created = _iso(_now())
        with self._lock:
            try:
                with self._conn:
                    cursor = self._conn.execute(
                        "INSERT INTO users (full_name, email, password_hash, created_at)"
                        " VALUES (?, ?, ?, ?)",
                        (full_name.strip(), normalized, hash_password(password), created),
                    )
            except sqlite3.IntegrityError:
                raise EmailTaken(normalized) from None
        return self.user_by_id(cursor.lastrowid)

    def user_by_id(self, user_id: int):
        with self._lock:
            return self._conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def user_by_email(self, email: str):
        with self._lock:
            return self._conn.execute(
                "SELECT * FROM users WHERE email = ?", (normalize_email(email),),
            ).fetchone()

    # -------------------------------------------------------------- sessions
    def create_session(self, user_id: int) -> str:
        token = new_session_token()
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (token_digest, user_id, created_at, expires_at)"
                " VALUES (?, ?, ?, ?)",
                (token_digest(token), user_id, _iso(now),
                 _iso(now + timedelta(days=SESSION_DAYS))),
            )
        return token

    def session_user(self, token: str):
        """Return the live session's user row, or None if absent or expired."""
        if not token:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE s.token_digest = ? AND s.expires_at > ?",
                (token_digest(token), _iso(_now())),
            ).fetchone()
        return row

    def revoke_session(self, token: str) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM sessions WHERE token_digest = ?", (token_digest(token),),
            )
        return cursor.rowcount > 0

    # ----------------------------------------------------------- preferences
    def set_preferences(self, user_id: int, author: str | None, title_contains: str | None):
        with self._lock, self._conn:
            if author is None and title_contains is None:
                self._conn.execute("DELETE FROM preferences WHERE user_id = ?", (user_id,))
            else:
                self._conn.execute(
                    "INSERT INTO preferences (user_id, author, title_contains, updated_at)"
                    " VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET author = excluded.author,"
                    " title_contains = excluded.title_contains, updated_at = excluded.updated_at",
                    (user_id, author, title_contains, _iso(_now())),
                )

    def get_preferences(self, user_id: int):
        with self._lock:
            return self._conn.execute(
                "SELECT * FROM preferences WHERE user_id = ?", (user_id,),
            ).fetchone()

    # --------------------------------------------------------------- activity
    def add_history(self, user_id: int, isbn: str) -> str:
        """Record one catalog book as read; return its added_at timestamp."""
        added_at = _iso(_now())
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO history (user_id, isbn, added_at) VALUES (?, ?, ?)",
                (user_id, isbn, added_at),
            )
            row = self._conn.execute(
                "SELECT added_at FROM history WHERE user_id = ? AND isbn = ?",
                (user_id, isbn),
            ).fetchone()
        return row["added_at"]

    def list_history(self, user_id: int):
        with self._lock:
            return self._conn.execute(
                "SELECT isbn, added_at FROM history WHERE user_id = ? ORDER BY added_at DESC, isbn",
                (user_id,),
            ).fetchall()

    def save_rating(self, user_id: int, isbn: str, rating: int) -> str:
        """Insert or replace one application 1-5 star rating; return its timestamp."""
        value = int(rating)
        if value < APP_RATING_MIN or value > APP_RATING_MAX:
            raise ValueError(f"Rating must be between {APP_RATING_MIN} and {APP_RATING_MAX} stars.")
        created_at = _iso(_now())
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO ratings (user_id, isbn, rating, created_at) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(user_id, isbn) DO UPDATE SET rating = excluded.rating,"
                " created_at = excluded.created_at",
                (user_id, isbn, value, created_at),
            )
        return created_at

    def list_ratings(self, user_id: int):
        with self._lock:
            return self._conn.execute(
                "SELECT isbn, rating, created_at FROM ratings WHERE user_id = ?"
                " ORDER BY created_at DESC, isbn",
                (user_id,),
            ).fetchall()

    def has_activity(self, user_id: int) -> bool:
        """True when the account has any persisted recommendation profile."""
        with self._lock:
            for table in ("preferences", "history", "ratings"):
                found = self._conn.execute(
                    f"SELECT 1 FROM {table} WHERE user_id = ? LIMIT 1", (user_id,),
                ).fetchone()
                if found:
                    return True
        return False

    # ------------------------------------------------- dataset reader linking
    def set_dataset_reader(self, user_id: int, reader_id: int):
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET dataset_reader_id = ? WHERE id = ?", (reader_id, user_id),
            )

    def dataset_reader_owner(self, reader_id: int):
        with self._lock:
            return self._conn.execute(
                "SELECT id FROM users WHERE dataset_reader_id = ?", (reader_id,),
            ).fetchone()

    @contextmanager
    def transaction(self):
        with self._lock, self._conn:
            yield self._conn
