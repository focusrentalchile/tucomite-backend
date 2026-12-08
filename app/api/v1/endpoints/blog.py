"""Public and super-admin blog endpoints."""

from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response

from app.api.deps import get_blog_service, require_super_admin
from app.core.config import settings
from app.domain.blog import BlogPostNotFound, BlogPostRecord, DuplicateBlogSlug
from app.schemas.blog import BlogPostListResponse, BlogPostPayload, BlogPostResponse
from app.services.blog_service import BlogService

router = APIRouter(prefix="/blog", tags=["blog"])


def _public_cover_url(slug: str) -> str:
    base = settings.api_public_url.rstrip("/")
    prefix = settings.api_v1_prefix.rstrip("/")
    return f"{base}{prefix}/blog/{slug}/cover"


def _response(post: BlogPostRecord, *, public_cover: bool = False) -> BlogPostResponse:
    cover = post.cover_image or ""
    if public_cover and cover and (
        cover.startswith("data:") or cover == "__stored_cover__"
    ):
        # Keep JSON small: browsers load the real image from /cover.
        cover = _public_cover_url(post.slug)
    return BlogPostResponse(
        id=post.id,
        slug=post.slug,
        title=post.title,
        seo_title=post.seo_title,
        keywords=post.keywords,
        description=post.description,
        body_html=post.body_html,
        cover_image=cover,
        cover_alt=post.cover_alt,
        category=post.category,
        author=post.author,
        published=post.published,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


def _decode_data_url(cover: str) -> tuple[bytes, str]:
    header, _, payload = cover.partition(",")
    if not payload:
        raise ValueError("empty data url")
    mime = "image/jpeg"
    if header.startswith("data:") and ";" in header:
        mime = header[5:].split(";", 1)[0] or mime
    if ";base64" in header:
        return base64.b64decode(payload, validate=False), mime
    return payload.encode("utf-8"), mime


@router.get("", response_model=BlogPostListResponse)
def list_public_posts(service: BlogService = Depends(get_blog_service)) -> BlogPostListResponse:
    """Return published posts for the public site (card fields only)."""
    posts = service.list_posts(published_only=True, include_body=False)
    return BlogPostListResponse(items=[_response(item, public_cover=True) for item in posts])


@router.get("/manage", response_model=BlogPostListResponse)
def list_managed_posts(
    service: BlogService = Depends(get_blog_service),
    _: object = Depends(require_super_admin),
) -> BlogPostListResponse:
    """Return every post for the platform super admin."""
    return BlogPostListResponse(items=[_response(item) for item in service.list_posts()])


@router.get("/{slug}/cover")
def get_public_cover(
    slug: str,
    service: BlogService = Depends(get_blog_service),
) -> Response:
    """Serve the article cover without embedding it in the JSON payload."""
    try:
        post = service.get_by_slug(slug, published_only=True)
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog cover not found.") from error

    cover = (post.cover_image or "").strip()
    if not cover:
        raise HTTPException(status_code=404, detail="Blog cover not found.")

    if cover.startswith("http://") or cover.startswith("https://"):
        return RedirectResponse(url=cover, status_code=302)

    if cover.startswith("data:"):
        try:
            content, mime = _decode_data_url(cover)
        except (ValueError, binascii.Error) as error:
            raise HTTPException(status_code=404, detail="Blog cover not found.") from error
        return Response(
            content=content,
            media_type=mime,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    raise HTTPException(status_code=404, detail="Blog cover not found.")


@router.get("/{slug}", response_model=BlogPostResponse)
def get_public_post(
    slug: str,
    service: BlogService = Depends(get_blog_service),
) -> BlogPostResponse:
    """Return one published post by slug."""
    try:
        return _response(service.get_by_slug(slug, published_only=True), public_cover=True)
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog post not found.") from error


@router.post("", response_model=BlogPostResponse, status_code=201)
def create_post(
    body: BlogPostPayload,
    service: BlogService = Depends(get_blog_service),
    _: object = Depends(require_super_admin),
) -> BlogPostResponse:
    """Create a blog article."""
    try:
        post = service.create_post(
            title=body.title,
            seo_title=body.seo_title,
            keywords=body.keywords,
            description=body.description,
            body_html=body.body_html,
            cover_image=body.cover_image,
            cover_alt=body.cover_alt,
            category=body.category,
            author=body.author,
            published=body.published,
            slug=body.slug,
        )
    except DuplicateBlogSlug as error:
        raise HTTPException(status_code=409, detail="Slug already exists.") from error
    return _response(post)


@router.put("/{post_id}", response_model=BlogPostResponse)
def update_post(
    post_id: str,
    body: BlogPostPayload,
    service: BlogService = Depends(get_blog_service),
    _: object = Depends(require_super_admin),
) -> BlogPostResponse:
    """Update a blog article."""
    try:
        post = service.update_post(
            post_id,
            title=body.title,
            seo_title=body.seo_title,
            keywords=body.keywords,
            description=body.description,
            body_html=body.body_html,
            cover_image=body.cover_image,
            cover_alt=body.cover_alt,
            category=body.category,
            author=body.author,
            published=body.published,
            slug=body.slug,
        )
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog post not found.") from error
    except DuplicateBlogSlug as error:
        raise HTTPException(status_code=409, detail="Slug already exists.") from error
    return _response(post)


@router.delete("/{post_id}", status_code=204)
def delete_post(
    post_id: str,
    service: BlogService = Depends(get_blog_service),
    _: object = Depends(require_super_admin),
) -> None:
    """Delete a blog article."""
    try:
        service.delete_post(post_id)
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog post not found.") from error
