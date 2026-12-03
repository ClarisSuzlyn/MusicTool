from __future__ import annotations

from app.services.compare import compare, entries_from_folder, entries_from_text, normalize_title


def test_normalize_title_removes_brackets():
    assert normalize_title("晴天 (Live)") == "晴天"
    assert normalize_title("Lemon【Remix】") == "lemon"


def test_text_reference_parses_artist_title():
    refs = entries_from_text("周杰伦 - 晴天\nLemon - 米津玄師")
    assert refs[0]["title"] == "晴天"
    assert refs[0]["artist"] == "周杰伦"


def test_compare_matches_title_and_artist():
    refs = entries_from_text("周杰伦 - 晴天")
    tracks = [{"id": "1", "title": "晴天", "artist": "周杰伦", "path": "x"}]
    result = compare(tracks, refs)
    assert result["summary"]["matched"] == 1
    assert result["matched"][0]["level"] == "标题+歌手"


def test_compare_does_not_reuse_reference():
    refs = entries_from_text("周杰伦 - 晴天")
    tracks = [{"id": "1", "title": "晴天", "artist": "周杰伦", "path": "x"}]
    result = compare(tracks + tracks, refs)
    assert result["summary"]["matched"] == 1


def test_folder_reference(tmp_path):
    (tmp_path / "周杰伦 - 晴天.flac").write_bytes(b"")
    refs = entries_from_folder(str(tmp_path))
    assert refs[0]["title"] == "晴天"
    assert refs[0]["artist"] == "周杰伦"


def test_compare_lists_handles_reversed_order():
    from app.services.compare import compare_lists, entries_from_text
    left = entries_from_text('晴天 - 周杰伦')
    right = entries_from_text('周杰伦 - 晴天')
    result = compare_lists(left, right)
    assert result['summary']['matched'] == 1
    assert result['summary']['only_left'] == 0


def test_compare_lists_marks_unique_entries():
    from app.services.compare import compare_lists, entries_from_text
    result = compare_lists(entries_from_text('A - 一'), entries_from_text('B - 二'))
    assert result['summary']['matched'] == 0
    assert len(result['only_left']) == 1 and len(result['only_right']) == 1
