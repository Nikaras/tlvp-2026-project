import pytest

from collab.settings import Settings, get_settings


def test_settings_are_read_once(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("COLLAB_SECRET", "s3cret")
    first = get_settings()
    monkeypatch.setenv("COLLAB_SECRET", "changed-later")
    assert get_settings() is first and first.secret_key == "s3cret"
    assert first.database == "" and first.home_posts == 8
    get_settings.cache_clear()


def test_settings_are_immutable() -> None:
    with pytest.raises(AttributeError):
        Settings().per_page = 50  # type: ignore[misc]
