"""Check GitHub for a newer ParcelHub and update with one click.

- Check: reads the version on GitHub (server/__init__.py on the main branch)
  and the matching notes from CHANGELOG.md. Done every 12 hours and on demand.
  The files are fetched by the id of the branch's newest commit, because GitHub
  serves a file fetched by branch name from a cache that can be five minutes old.
- Update: backs up data/, downloads the new code, replaces only code files
  (never data/, .env, .venv/, custom_carriers/, backups/), installs requirements
  and restarts ParcelHub.

Set PARCELHUB_SELF_UPDATE=0 to turn one-click updates off.
The copies of data/ go to ~/parcel-hub-backups, or to backups/ beside the code in
Docker; PARCELHUB_BACKUPS names another folder.
"""
import io
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

import httpx

from . import __version__, db

log = logging.getLogger("parcelhub")

REPO = os.environ.get("PARCELHUB_UPDATE_REPO", "Moriel-Malinski/parcel-hub")
BRANCH = os.environ.get("PARCELHUB_UPDATE_BRANCH", "main")
APP_DIR = Path(__file__).resolve().parent.parent
KEEP = {"data", ".env", ".venv", "venv", ".git", "custom_carriers", "backups"}
CHECK_EVERY_HOURS = 12

_state = {"running": False, "error": None, "stage": None}


def _v(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s or "0")[:3])


def self_update_allowed() -> bool:
    if os.environ.get("PARCELHUB_SELF_UPDATE", "1") == "0":
        return False
    # In Docker, updating works only when the code folder is mounted from the host
    # (as in docker-compose.yml); otherwise the update would vanish on the next restart.
    if Path("/.dockerenv").exists() and not os.access(APP_DIR / "run.py", os.W_OK):
        return False
    return True


def _head() -> str | None:
    """The id of the newest commit on the branch, from GitHub's API.

    A file fetched by this id is never out of date. One fetched by the branch's name can be up to
    five minutes old, so a check made right after a release would still say "up to date".
    """
    try:
        r = httpx.get(f"https://api.github.com/repos/{REPO}/commits/{BRANCH}",
                      headers={"Accept": "application/vnd.github.sha"}, timeout=15, follow_redirects=True)
        r.raise_for_status()
        sha = r.text.strip()
        return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None
    except Exception:
        return None  # the API can't be reached or its hourly limit is used up: the branch's name still works


def _raw(path: str, ref: str | None = None) -> str:
    r = httpx.get(f"https://raw.githubusercontent.com/{REPO}/{ref or BRANCH}/{path}", timeout=20, follow_redirects=True)
    r.raise_for_status()
    return r.text


def _notes_since(changelog: str, current: str) -> list[dict]:
    """CHANGELOG.md sections ('## 0.6.0 — title' + bullet lines) newer than `current`."""
    out = []
    for block in re.split(r"(?m)^## ", changelog)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"v?(\d+\.\d+\.\d+)\s*(?:[—-]\s*(.*))?", head.strip())
        if not m or _v(m.group(1)) <= _v(current):
            continue
        items = [ln.strip()[2:].strip() for ln in body.splitlines() if ln.strip().startswith(("- ", "* "))]
        out.append({"version": m.group(1), "title": (m.group(2) or "").strip(), "items": items[:12]})
    return out


def check(force: bool = False) -> dict:
    cached = db.kv_get("update_check")
    if cached and not force and time.time() - cached.get("checked_ts", 0) < 3600:
        cached["current"] = __version__
        cached["available"] = _v(cached.get("latest", "0")) > _v(__version__)
        return cached
    try:
        commit = _head()
        latest = re.search(r'__version__\s*=\s*"([^"]+)"', _raw("server/__init__.py", commit)).group(1)
        try:
            notes = _notes_since(_raw("CHANGELOG.md", commit), __version__)
        except Exception:
            notes = []
        res = {"latest": latest, "notes": notes, "error": None, "commit": commit}
    except Exception as e:
        res = {"latest": (cached or {}).get("latest"), "notes": (cached or {}).get("notes", []),
               "commit": (cached or {}).get("commit"), "error": f"Can't reach GitHub: {e}"}
    res.update({"checked_at": db.now_iso(), "checked_ts": time.time(), "repo": REPO})
    db.kv_set("update_check", res)
    res["current"] = __version__
    res["available"] = bool(res.get("latest")) and _v(res["latest"]) > _v(__version__)
    return res


def status() -> dict:
    return {"running": _state["running"], "stage": _state["stage"], "error": _state["error"],
            "allowed": self_update_allowed(), "current": __version__}


def backup_root() -> Path:
    """The folder that holds the copies of data/ made before each update."""
    custom = os.environ.get("PARCELHUB_BACKUPS")
    if custom:
        return Path(custom)
    if Path("/.dockerenv").exists():
        # A container's home folder is thrown away with the container. The code folder is the one
        # mounted from the host (see self_update_allowed), so the copies are kept beside the code.
        return APP_DIR / "backups"
    return Path.home() / "parcel-hub-backups"


def _backup_data() -> Path | None:
    data = Path(db.DATA_DIR)
    if not data.exists():
        return None
    dest = backup_root() / f"data-{datetime.now():%Y-%m-%d_%H-%M-%S}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(data, dest, ignore=shutil.ignore_patterns("*.db-wal", "*.db-shm"))
    # The live database is copied safely through SQLite itself.
    src_db = data / "parcelhub.db"
    if src_db.exists():
        import sqlite3
        with sqlite3.connect(dest / "parcelhub.db") as out:
            db.conn().backup(out)
    return dest


def _download() -> Path:
    # The commit the check saw, so that what is installed is the version that was shown.
    commit = (db.kv_get("update_check") or {}).get("commit")
    url = f"https://codeload.github.com/{REPO}/zip/{commit or 'refs/heads/' + BRANCH}"
    r = httpx.get(url, timeout=120, follow_redirects=True)
    r.raise_for_status()
    tmp = Path(tempfile.mkdtemp(prefix="parcelhub-update-"))
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        for name in z.namelist():  # refuse paths that would escape the folder
            if name.startswith("/") or ".." in Path(name).parts:
                raise RuntimeError("Unsafe file in update")
        z.extractall(tmp)
    roots = [p for p in tmp.iterdir() if p.is_dir()]
    if len(roots) != 1 or not (roots[0] / "run.py").exists() or not (roots[0] / "server").is_dir():
        raise RuntimeError("Downloaded update doesn't look like ParcelHub")
    return roots[0]


def _copy_code(src: Path) -> None:
    for item in src.iterdir():
        if item.name in KEEP:
            continue
        dest = APP_DIR / item.name
        if item.is_dir():
            shutil.copytree(item, dest, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest)


def _restart() -> None:
    time.sleep(1.5)  # let the HTTP response reach the browser first
    log.info("Restarting ParcelHub after update")
    args = [sys.executable, str(APP_DIR / "run.py"), *[a for a in sys.argv[1:]]]
    if "--no-browser" not in args:
        args.append("--no-browser")
    if os.name == "nt":
        # Windows: start the new copy in this same window once this one has exited.
        subprocess.Popen([sys.executable, "-c",
                          "import time,subprocess,sys; time.sleep(2); "
                          f"sys.exit(subprocess.call({args!r}, cwd={str(APP_DIR)!r}))"],
                         cwd=str(APP_DIR))
        os._exit(0)
    os.chdir(APP_DIR)
    os.execv(sys.executable, args)


def _run() -> None:
    try:
        _state.update(stage="backup", error=None)
        backup = _backup_data()
        log.info("Data backed up to %s", backup)
        _state["stage"] = "download"
        src = _download()
        _state["stage"] = "install"
        _copy_code(src)
        shutil.rmtree(src.parent, ignore_errors=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                        "-r", str(APP_DIR / "requirements.txt")], check=False, cwd=str(APP_DIR))
        _state["stage"] = "restart"
        db.kv_set("update_check", None)
        _restart()
    except Exception as e:
        log.exception("Update failed")
        _state.update(error=str(e), stage=None)
    finally:
        _state["running"] = False


def apply() -> dict:
    if not self_update_allowed():
        return {"ok": False, "error": "One-click update is turned off here (Docker or PARCELHUB_SELF_UPDATE=0)."}
    if _state["running"]:
        return {"ok": True, "already": True}
    _state["running"] = True
    threading.Thread(target=_run, daemon=True, name="parcelhub-update").start()
    return {"ok": True}


def background_check_due() -> bool:
    c = db.kv_get("update_check")
    return not c or time.time() - c.get("checked_ts", 0) > CHECK_EVERY_HOURS * 3600
