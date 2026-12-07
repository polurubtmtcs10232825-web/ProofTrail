"""Local ProofTrail workstation authentication, isolated from forensic storage."""
import hashlib
import hmac
import secrets
import sqlite3
import json
import os
import shutil
import tarfile
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SALT_BYTES = 16
KEY_BYTES = 32
SCRYPT = {"n": 2**14, "r": 8, "p": 1}
WINDOW_SECONDS = 60
MAX_FAILURES = 5
DEMO_RECORDS = {
    "analyst1": ("Analyst 1", "Forensic Analyst", "05a862940fc9e4f8aa51f01e9c05bf14", "40f138935b529a428777bc05ea7a353e06e9c0f3f02b27bf01bed7a3609ca50d"),
    "analyst2": ("Analyst 2", "Forensic Analyst", "48c0f6f6bbba3debb084f1af79c23a4d", "a42d078e4eb6469bb002afd237778c9ecf7fe9c6f8f0debe9bdeac4668bc01f0"),
}

def _utc():
    return datetime.now(timezone.utc).isoformat()

class AuthStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    username TEXT PRIMARY KEY, display_name TEXT NOT NULL, role TEXT NOT NULL,
                    salt BLOB NOT NULL, password_hash BLOB NOT NULL, n INTEGER NOT NULL,
                    r INTEGER NOT NULL, p INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auth_audit (
                    id INTEGER PRIMARY KEY, username TEXT, event TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL, session_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_attempts (
                    session_id TEXT PRIMARY KEY, window_start REAL NOT NULL, failures INTEGER NOT NULL
                );
            """)
            for username, (display, role, salt, digest) in DEMO_RECORDS.items():
                db.execute("INSERT OR IGNORE INTO accounts VALUES (?,?,?,?,?,?,?,?)", (username, display, role, bytes.fromhex(salt), bytes.fromhex(digest), SCRYPT["n"], SCRYPT["r"], SCRYPT["p"]))

    def _audit(self, username, event, session_id, db):
        db.execute("INSERT INTO auth_audit(username,event,timestamp_utc,session_id) VALUES (?,?,?,?)", (username, event, _utc(), session_id))

    def authenticate(self, username, password, session_id, now=None):
        now = now if now is not None else datetime.now(timezone.utc).timestamp()
        username = (username or "").strip()
        with sqlite3.connect(self.path) as db:
            attempt = db.execute("SELECT window_start, failures FROM login_attempts WHERE session_id=?", (session_id,)).fetchone()
            if attempt and now - attempt[0] < WINDOW_SECONDS and attempt[1] >= MAX_FAILURES:
                self._audit(username or None, "login_throttled", session_id, db)
                return False, None, "throttled"
            row = db.execute("SELECT username,display_name,role,salt,password_hash,n,r,p FROM accounts WHERE username=?", (username,)).fetchone()
            if row:
                _, display, role, salt, expected, n, r, p = row
                actual = hashlib.scrypt((password or "").encode(), salt=salt, n=n, r=r, p=p, dklen=KEY_BYTES)
                valid = hmac.compare_digest(actual, expected)
            else:
                valid = False
            if not valid:
                if not attempt or now - attempt[0] >= WINDOW_SECONDS:
                    db.execute("INSERT OR REPLACE INTO login_attempts VALUES (?,?,?)", (session_id, now, 1))
                else:
                    db.execute("UPDATE login_attempts SET failures=failures+1 WHERE session_id=?", (session_id,))
                self._audit(username or None, "login_failure", session_id, db)
                return False, None, "invalid"
            db.execute("DELETE FROM login_attempts WHERE session_id=?", (session_id,))
            self._audit(username, "login_success", session_id, db)
            return True, {"username": username, "display_name": display, "role": role}, None

    def audit(self, username, event, session_id):
        with sqlite3.connect(self.path) as db:
            self._audit(username, event, session_id, db)

def clear_sensitive_state(session):
    for key in list(session):
        if key in {"selected_case", "active_case"} or any(key.startswith(prefix) for prefix in ("gated_", "investig", "comparison", "model_", "proof", "report", "monitor", "receipt")):
            session.pop(key, None)

def workspace_is_designated_demo(root):
    """Only an explicit marker on a canonical local workspace permits reset."""
    root = Path(root)
    try:
        return (root / ".prooftrail-demo-workspace").is_file() and root.resolve() == root and not root.is_symlink()
    except OSError:
        return False

def workspace_inventory(root):
    root = Path(root)
    counts = {"cases": 0, "evidence copies": 0, "normalized events": 0,
              "reports": 0, "investigation results": 0, "model comparisons": 0}
    def count_table(path, table, key):
        try:
            with sqlite3.connect(path) as db:
                counts[key] = int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        except (OSError, sqlite3.Error):
            pass
    count_table(root / "prooftrail.sqlite3", "cases", "cases")
    count_table(root / "prooftrail.sqlite3", "evidence", "evidence copies")
    count_table(root / "events.sqlite3", "events", "normalized events")
    reports = root / "reports"
    if reports.exists():
        counts["reports"] = sum(1 for p in reports.rglob("*") if p.is_file())
    history = root / "investigation_history"
    if history.exists():
        counts["investigation results"] = sum(1 for p in history.rglob("*") if p.is_file())
    comparisons = root / "model_comparisons"
    if comparisons.exists():
        counts["model comparisons"] = sum(1 for p in comparisons.rglob("*") if p.is_file())
    return counts

@contextmanager
def reset_lock(root):
    """Cross-session/process reset exclusion using an advisory lock and marker."""
    import fcntl
    root = Path(root)
    lock_path = root / ".prooftrail-reset.lock"
    marker = root / ".prooftrail-reset-in-progress"
    with open(lock_path, "a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker.write_text(str(os.getpid()), encoding="utf-8")
        try:
            yield
        finally:
            marker.unlink(missing_ok=True)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

def reset_workspace(root, *, init_db, init_event_db, init_blockchain_db):
    """Archive and reset only the active demonstration stores; fail closed."""
    root = Path(root)
    if not workspace_is_designated_demo(root):
        raise ValueError("Workspace is not an explicitly designated demonstration workspace")
    resolved = root.resolve()
    if resolved in {Path("/"), Path.home(), Path.cwd().resolve()} and not (root / ".prooftrail-demo-workspace").is_file():
        raise ValueError("Unsafe reset workspace")
    counts = workspace_inventory(root)
    for name in ("prooftrail.sqlite3", "events.sqlite3", "prooftrail_blockchain.sqlite3", "vault", "reports", "monitor_state", "investigation_history", "model_comparisons"):
        candidate = root / name
        if candidate.is_symlink():
            raise ValueError(f"Unsafe symlink in active workspace: {name}")
        if candidate.is_dir():
            for child in candidate.rglob("*"):
                if child.is_symlink():
                    raise ValueError(f"Unsafe symlink in active workspace: {child.relative_to(root)}")
    backup_dir = root / "backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = backup_dir / f"prooftrail-workspace-{stamp}-{secrets.token_hex(4)}.tar.gz"
    manifest = {"workspace": str(resolved), "created_utc": _utc(), "inventory": counts,
                "included": ["prooftrail.sqlite3", "events.sqlite3", "prooftrail_blockchain.sqlite3", "vault", "reports", "monitor_state", "investigation_history", "model_comparisons"]}
    with reset_lock(root):
        try:
            with tarfile.open(archive, "w:gz") as tar:
                for name in manifest["included"]:
                    path = root / name
                    if path.exists() and not path.is_symlink():
                        tar.add(path, arcname=name, recursive=True)
                payload = json.dumps(manifest, sort_keys=True).encode()
                info = tarfile.TarInfo("RESET-MANIFEST.json"); info.size = len(payload); info.mtime = time.time()
                import io
                tar.addfile(info, io.BytesIO(payload))
            with tarfile.open(archive, "r:gz") as tar:
                if tar.getmember("RESET-MANIFEST.json") is None:
                    raise ValueError("Archive manifest missing")
                if json.loads(tar.extractfile("RESET-MANIFEST.json").read()) != manifest:
                    raise ValueError("Archive manifest verification failed")
        except Exception:
            archive.unlink(missing_ok=True)
            raise
        # Remove only fixed, active paths. Never follow or recursively target a user path.
        for name in ("prooftrail.sqlite3", "events.sqlite3", "prooftrail_blockchain.sqlite3", "monitor_state", "investigation_history", "model_comparisons"):
            path = root / name
            if path.is_symlink():
                raise ValueError(f"Unsafe symlink in active workspace: {name}")
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
        # reports/ and vault/ are also Python packages in this repository. Remove
        # generated artifacts only; never delete application source files.
        reports = root / "reports"
        if reports.exists():
            for child in reports.iterdir():
                if child.name == "__pycache__":
                    shutil.rmtree(child)
                elif child.is_file() and child.suffix != ".py":
                    child.unlink()
                elif child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
        vault = root / "vault"
        if vault.exists():
            if vault.is_symlink():
                raise ValueError("Unsafe vault symlink")
            for child in vault.iterdir():
                if child.name != "keys" and child.name != "__pycache__" and child.suffix != ".py":
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                elif child.name == "__pycache__":
                    shutil.rmtree(child)
        init_db(root / "prooftrail.sqlite3")
        init_event_db(root / "events.sqlite3")
        init_blockchain_db(root / "prooftrail_blockchain.sqlite3")
    return archive, counts

def render_auth_gate(st, store, timeout_seconds=1800):
    session = st.session_state
    sid = session.setdefault("auth_session_id", secrets.token_urlsafe(18))
    auth = session.get("authenticated")
    if auth:
        last = datetime.fromisoformat(auth["last_activity"]).timestamp()
        now = datetime.now(timezone.utc)
        if now.timestamp() - last > timeout_seconds:
            store.audit(auth["username"], "session_expired", sid)
            clear_sensitive_state(session)
            session.pop("authenticated", None)
            st.warning("Your session expired. Please sign in again.")
        else:
            auth["last_activity"] = now.isoformat()
            return True
    st.markdown("""<style>
    .pt-auth {max-width:520px;margin:8vh auto 0;padding:2.5rem 3rem;background:#182333;border:1px solid #2d4059;border-radius:12px;box-shadow:0 18px 50px #07111f99;text-align:center}
    .pt-auth h1 {color:#e8f0fa;margin-bottom:.25rem}.pt-auth p {color:#aebed0}
    </style><div class='pt-auth'><h1>Forensic Workstation - ProofTrail</h1></div>""", unsafe_allow_html=True)
    with st.form("prooftrail_login"):
        username = st.text_input("Analyst username", autocomplete="username")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Sign in", use_container_width=True)
    if submitted:
        ok, record, reason = store.authenticate(username, password, sid)
        if ok:
            record["login_utc"] = datetime.now(timezone.utc).isoformat()
            record["last_activity"] = record["login_utc"]
            session["authenticated"] = record
            st.rerun()
        st.error("Too many attempts; try again shortly." if reason == "throttled" else "Invalid username or password.")
    st.stop()
