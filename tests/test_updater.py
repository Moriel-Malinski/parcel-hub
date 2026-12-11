"""One-click update: private folders are never replaced, and the copy of data/ made before an
update is kept where it survives (in Docker a container's home folder does not)."""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import updater  # noqa: E402


def test_private_folders_are_never_replaced(tmp_path, monkeypatch):
    new, app = tmp_path / "new", tmp_path / "app"
    for folder in ("server", "data", "backups", "custom_carriers"):
        for root, text in ((new, "new"), (app, "old")):
            (root / folder).mkdir(parents=True)
            (root / folder / "file.txt").write_text(text)
    (new / ".env").write_text("new")
    (app / ".env").write_text("old")
    (new / "run.py").write_text("new")
    monkeypatch.setattr(updater, "APP_DIR", app)
    updater._copy_code(new)
    assert (app / "server" / "file.txt").read_text() == "new"
    assert (app / "run.py").read_text() == "new"
    for kept in ("data/file.txt", "backups/file.txt", "custom_carriers/file.txt", ".env"):
        assert (app / kept).read_text() == "old", kept


def test_where_backups_go(tmp_path, monkeypatch):
    exists = Path.exists
    in_docker = {"yes": False}
    monkeypatch.setattr(Path, "exists",
                        lambda self, **kw: in_docker["yes"] if str(self) == "/.dockerenv" else exists(self, **kw))
    monkeypatch.delenv("PARCELHUB_BACKUPS", raising=False)
    assert updater.backup_root() == Path.home() / "parcel-hub-backups"
    in_docker["yes"] = True      # beside the code, which is the folder mounted from the host
    assert updater.backup_root() == updater.APP_DIR / "backups"
    assert "backups" in updater.KEEP
    monkeypatch.setenv("PARCELHUB_BACKUPS", str(tmp_path))
    assert updater.backup_root() == tmp_path


def test_backup_folders_stay_out_of_git_and_images():
    root = Path(__file__).resolve().parent.parent
    for name in (".gitignore", ".dockerignore"):
        assert "backups/" in (root / name).read_text(encoding="utf-8").split(), name


# ---- the check for a new version ----

class _Reply:
    def __init__(self, text="", status=200, content=b""):
        self.text, self.status_code, self.content = text, status, content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _github(monkeypatch, sha, version, api_ok=True):
    """A stand-in for GitHub. Returns the list of addresses that were asked for."""
    asked = []

    def get(url, **kwargs):
        asked.append(url)
        if url.startswith("https://api.github.com/"):
            return _Reply(sha) if api_ok else _Reply("API rate limit exceeded", 403)
        if url.endswith("/server/__init__.py"):
            return _Reply(f'__version__ = "{version}"\n')
        if url.endswith("/CHANGELOG.md"):
            return _Reply("# Changelog\n")
        if url.startswith("https://codeload.github.com/"):
            import io
            import zipfile
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as z:
                z.writestr("parcel-hub-x/run.py", "")
                z.writestr("parcel-hub-x/server/__init__.py", f'__version__ = "{version}"\n')
            return _Reply(content=data.getvalue())
        raise AssertionError(url)

    monkeypatch.setattr(updater.httpx, "get", get)
    return asked


def test_check_reads_the_newest_commit_so_a_new_release_shows_at_once(monkeypatch):
    # GitHub serves a file fetched by branch name from a cache of up to five minutes.
    sha = "a1b2c3d4e5" * 4
    asked = _github(monkeypatch, sha, "99.0.0")
    res = updater.check(force=True)
    assert (res["latest"], res["available"], res["commit"], res["error"]) == ("99.0.0", True, sha, None)
    assert f"https://raw.githubusercontent.com/{updater.REPO}/{sha}/server/__init__.py" in asked
    assert f"https://raw.githubusercontent.com/{updater.REPO}/{sha}/CHANGELOG.md" in asked
    assert not any(f"/{updater.BRANCH}/" in url for url in asked if "raw.githubusercontent" in url)


def test_check_works_when_the_api_cannot_be_used(monkeypatch):
    for sha, ok in (("", False), ("<html>not an id</html>", True)):
        asked = _github(monkeypatch, sha, "99.0.0", api_ok=ok)
        res = updater.check(force=True)
        assert (res["latest"], res["available"], res["commit"], res["error"]) == ("99.0.0", True, None, None)
        assert f"https://raw.githubusercontent.com/{updater.REPO}/{updater.BRANCH}/server/__init__.py" in asked


def test_update_downloads_the_commit_that_the_check_saw(monkeypatch):
    sha = "f0e1d2c3b4" * 4
    asked = _github(monkeypatch, sha, "99.0.0")
    updater.check(force=True)
    root = updater._download()
    assert (root / "run.py").exists()
    assert asked[-1] == f"https://codeload.github.com/{updater.REPO}/zip/{sha}"

    updater.db.kv_set("update_check", None)   # no check on record: the branch as it is now
    updater._download()
    assert asked[-1] == f"https://codeload.github.com/{updater.REPO}/zip/refs/heads/{updater.BRANCH}"
