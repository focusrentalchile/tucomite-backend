"""Unit tests for blog cover file materialization."""

from pathlib import Path

from app.core import config
from app.services import blog_cover_storage as storage


def test_materialize_cover_writes_jpeg_and_returns_cover_url(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(config.settings, "blog_cover_dir", str(tmp_path))
    monkeypatch.setattr(config.settings, "api_public_url", "https://api.tucomite.cl")

    data_url = "data:image/jpeg;base64,/9j/4AAQ"
    result = storage.materialize_cover("post-1", data_url, slug="mi-nota")

    assert result == "https://api.tucomite.cl/api/v1/blog/mi-nota/cover"
    written = tmp_path / "post-1.jpg"
    assert written.is_file()
    assert written.read_bytes() == storage.decode_data_url(data_url)[0]


def test_materialize_keeps_http_url(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config.settings, "blog_cover_dir", str(tmp_path))
    url = "https://cdn.example.com/cover.jpg"
    assert storage.materialize_cover("post-2", url, slug="x") == url
