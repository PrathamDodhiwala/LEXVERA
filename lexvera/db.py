from __future__ import annotations
import hashlib, secrets, sqlite3, os, time
from pathlib import Path
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.getenv("LEXVERA_DATA_DIR", str(ROOT / "runtime"))).resolve()
DB = RUNTIME / "lexvera.sqlite"
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expiry INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, doc_key TEXT NOT NULL UNIQUE, title TEXT NOT NULL, kind TEXT NOT NULL, edition TEXT NOT NULL, url TEXT NOT NULL, original TEXT NOT NULL, sha256 TEXT NOT NULL, demo INTEGER NOT NULL DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sections(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE, number TEXT NOT NULL, heading TEXT NOT NULL, body TEXT NOT NULL, page_start INTEGER NOT NULL, page_end INTEGER NOT NULL, UNIQUE(document_id,number));
CREATE TABLE IF NOT EXISTS threads(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),title TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS answers(id INTEGER PRIMARY KEY,thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,question TEXT NOT NULL,result TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS pins(thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,PRIMARY KEY(thread_id,section_id));
CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY,user_id INTEGER,mode TEXT NOT NULL,status TEXT NOT NULL,latency_ms INTEGER NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
"""
@contextmanager
def connect():
    RUNTIME.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(DB,timeout=15)
    con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def init():
    with connect() as con:
        con.executescript(SCHEMA)

def digest(password,salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()

def create_user(username,password):
    if not 3 <= len(username) <= 64 or not 10 <= len(password) <= 256:
        raise ValueError("Username must be 3–64 characters; password 10–256.")
    salt=secrets.token_hex(16)
    with connect() as con:
        con.execute("INSERT INTO users(username,salt,digest) VALUES(?,?,?)",(username,salt,digest(password,salt)))

def authenticate(username,password):
    if len(password)>256: return None
    with connect() as con:
        row=con.execute("SELECT * FROM users WHERE username=?",(username,)).fetchone()
    if row and secrets.compare_digest(row["digest"],digest(password,row["salt"])):
        return row["id"]
    return None

def session_create(uid):
    token=secrets.token_urlsafe(32)
    with connect() as con:
        con.execute("DELETE FROM sessions WHERE expiry<?",(int(time.time()),))
        con.execute("INSERT INTO sessions VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),uid,int(time.time())+8*3600))
    return token

def session_user(token):
    if not token or len(token)>128: return None
    with connect() as con:
        row=con.execute("SELECT users.id,username FROM sessions JOIN users ON users.id=sessions.user_id WHERE token_hash=? AND expiry>?",(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()
    return dict(row) if row else None

def section_rows(demo=False):
    with connect() as con:
        return [dict(r) for r in con.execute("""SELECT s.*,d.doc_key,d.title,d.kind,d.edition,d.url,d.demo
            FROM sections s JOIN documents d ON d.id=s.document_id WHERE d.demo=? ORDER BY d.id,s.id""",(int(demo),))]
