from pathlib import Path
import wave

from app.services.convert import collect_folder, plan


def _wav(path: Path, seconds: float = 0.2) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * int(16000 * seconds))


def test_collect_folder_reads_files_without_database(tmp_path):
    _wav(tmp_path / "周杰伦 - 晴天.wav")
    (tmp_path / "sub").mkdir()
    _wav(tmp_path / "sub" / "米津玄師 - Lemon.wav")
    rows = collect_folder(str(tmp_path))
    assert len(rows) == 2
    assert rows[0]["id"].startswith("local:")
    assert all(Path(row["path"]).exists() for row in rows)


def test_plan_accepts_plain_folder(tmp_path):
    _wav(tmp_path / "a.wav")
    result = plan(None, [], "mp3", 192, str(tmp_path / "out"), True, folder=str(tmp_path))
    assert result["summary"]["tracks"] == 1
    assert result["items"][0]["destination"].endswith(".mp3")
    assert str(tmp_path / "out") in result["items"][0]["destination"]
