"""SQLite storage for authenticated sessions only."""
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts(
                name TEXT PRIMARY KEY, salt BLOB NOT NULL, digest BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(
                sender TEXT, recipient TEXT, body TEXT);
        """)
        if "created" not in {r[1] for r in db.execute("PRAGMA table_info(messages)")}:
            db.execute("ALTER TABLE messages ADD COLUMN created TEXT")


def authenticate(db, name, password, register):
    row = db.execute("SELECT salt,digest FROM accounts WHERE name=?", (name,)).fetchone()
    salt = row[0] if row else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    if not register:
        return bool(row and hmac.compare_digest(row[1], digest))
    with db:
        return db.execute("INSERT OR IGNORE INTO accounts VALUES(?,?,?)",
                          (name, salt, digest)).rowcount == 1


def save(db, sender, recipient, body):
    with db:
        db.execute("INSERT INTO messages(sender,recipient,body,created) VALUES(?,?,?,CURRENT_TIMESTAMP)", (sender, recipient, body))


def history(db, name):
    rows = db.execute("""
        SELECT sender,recipient,body,created FROM messages
        WHERE recipient IS NULL OR sender=? OR recipient=?
        ORDER BY rowid DESC LIMIT 20
    """, (name, name)).fetchall()
    for sender, recipient, body, created in reversed(rows):
        channel = f"DM {sender} -> {recipient}" if recipient else f"GROUP {sender}"
        stamp = f"[{created} UTC] " if created else ""
        yield f"HIST {stamp}{channel} {body}\n"
