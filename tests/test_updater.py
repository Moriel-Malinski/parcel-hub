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
