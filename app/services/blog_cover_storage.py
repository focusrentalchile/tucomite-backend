"""Persist blog covers as files so public pages can load them quickly."""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

from app.core.config import settings

_MIME_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}


def blog_cover_dir() -> Path:
    """Directory for materialized blog cover files."""
    configured = (settings.blog_cover_dir or "").strip()
    if configured:
        path = Path(configured)
    else:
        path = Path(__file__).resolve().parents[2] / "storage" / "blog-covers"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cover_file_path(post_id: str, ext: str = "jpg") -> Path:
    """Absolute path for one post cover."""
    safe_ext = ext.lower().lstrip(".") or "jpg"
    return blog_cover_dir() / f"{post_id}.{safe_ext}"


def cover_endpoint_url(slug: str) -> str:
    """Public API URL that streams the cover file (works behind /api nginx)."""
    base = settings.api_public_url.rstrip("/")
    prefix = settings.api_v1_prefix.rstrip("/")
    return f"{base}{prefix}/blog/{slug}/cover"


def media_cover_url(post_id: str, ext: str = "jpg") -> str:
    """Direct static URL (optional; requires /media on the API host)."""
    base = settings.api_public_url.rstrip("/")
    safe_ext = ext.lower().lstrip(".") or "jpg"
    return f"{base}/media/blog-covers/{post_id}.{safe_ext}"


def find_cover_file(post_id: str) -> Path | None:
    """Return an existing cover file for the post, if any."""
    directory = blog_cover_dir()
    for path in directory.glob(f"{post_id}.*"):
        if path.is_file():
            return path
    return None


def decode_data_url(cover: str) -> tuple[bytes, str]:
    """Decode a data-URL image into bytes and mime type."""
    header, _, payload = cover.partition(",")
    if not payload:
        raise ValueError("empty data url")
    mime = "image/jpeg"
    if header.startswith("data:") and ";" in header:
        mime = header[5:].split(";", 1)[0] or mime
    if ";base64" in header:
        return base64.b64decode(payload, validate=False), mime
    return payload.encode("utf-8"), mime


def materialize_cover(post_id: str, cover_image: str, *, slug: str) -> str:
    """
    Persist a cover and return the value to store in the database.

    - Empty stays empty.
    - http(s) URLs are kept (already fast).
    - data: URLs are written under storage/blog-covers and replaced by the
      public /blog/{slug}/cover URL (served as FileResponse with cache).
    """
    cover = (cover_image or "").strip()
    if not cover:
        return ""

    if cover.startswith("http://") or cover.startswith("https://"):
        return cover

    if not cover.startswith("data:"):
        return cover

    try:
        content, mime = decode_data_url(cover)
    except (ValueError, binascii.Error):
        return ""

    ext = _MIME_EXT.get(mime.lower(), "jpg")
    path = cover_file_path(post_id, ext)
    for old in blog_cover_dir().glob(f"{post_id}.*"):
        if old != path and old.is_file():
            old.unlink(missing_ok=True)
    path.write_bytes(content)
    return cover_endpoint_url(slug)


def ensure_cover_file(post_id: str, cover_image: str, *, slug: str) -> Path | None:
    """Ensure a cover exists on disk. Migrates legacy data-URL rows when needed."""
    existing = find_cover_file(post_id)
    if existing is not None:
        return existing

    cover = (cover_image or "").strip()
    if cover.startswith("data:"):
        url = materialize_cover(post_id, cover, slug=slug)
        if not url:
            return None
        return find_cover_file(post_id)

    return None
