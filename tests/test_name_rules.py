from __future__ import annotations

from app.classify.name_rules import classify_name


def test_whitelist_wins(settings):
    result = classify_name("义勇军进行曲", "", "义勇军进行曲.flac", settings)
    assert result.language == "zh"
    assert result.source == "whitelist"
    assert result.need_audio is False


def test_instrumental_tag(settings):
    result = classify_name("森林", "BGM", "BGM - 森林.wav", settings)
    assert result.language == "instrumental"
    assert result.confidence >= 0.95
    assert result.need_audio is False


def test_japanese_kana(settings):
    result = classify_name("レモン", "米津玄師", "レモン.flac", settings)
    assert result.language == "ja"
    assert result.need_audio is False


def test_korean_hangul(settings):
    result = classify_name("사랑", "", "사랑.mp3", settings)
    assert result.language == "ko"
    assert result.need_audio is False


def test_chinese_han_needs_audio(settings):
    result = classify_name("晴天", "周杰伦", "晴天.flac", settings)
    assert result.language == "zh"
    assert result.need_audio is True


def test_plain_latin_needs_audio(settings):
    result = classify_name("Hello", "Adele", "Hello.mp3", settings)
    assert result.language == "en"
    assert result.need_audio is True


def test_spanish_diacritics(settings):
    result = classify_name("Corazón", "", "Corazón.mp3", settings)
    assert result.language == "other"



def test_broken_metadata_is_treated_as_empty():
    from app.library import _looks_broken
    assert _looks_broken("\ufffd\ufffd - \ufffd\ufffd")
    assert not _looks_broken("周杰伦 - 晴天")
    assert not _looks_broken("米津玄師 - Lemon")
