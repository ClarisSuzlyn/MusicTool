from app import dialogs
from app.api import Api
from app.classify.pipeline import JobManager
from app.store import Store


def test_browser_mode_uses_native_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(dialogs, "pick", lambda kind="folder": r"D:\Music\测试")
    store = Store(tmp_path / "dialogs.db")
    try:
        api = Api(store, JobManager())
        assert api.pick_folder()["path"] == r"D:\Music\测试"
        assert api.pick_file()["path"] == r"D:\Music\测试"
    finally:
        store.close()


def test_dialog_pick_returns_string(monkeypatch):
    monkeypatch.setattr(dialogs, "_windows_dialog", lambda kind: "")
    monkeypatch.setattr(dialogs, "_tk_dialog", lambda kind: "")
    assert dialogs.pick("folder") == ""


def test_broken_metadata_helper():
    from app.library import _looks_broken

    assert _looks_broken("正常标题") is False
    assert _looks_broken("��������") is True
    assert _looks_broken("") is False
