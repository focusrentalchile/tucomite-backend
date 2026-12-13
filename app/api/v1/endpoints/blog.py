"""Public and super-admin blog endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.api.deps import get_blog_service, require_super_admin
from app.core.config import settings
from app.domain.blog import BlogPostNotFound, BlogPostRecord, DuplicateBlogSlug
from app.schemas.blog import BlogPostListResponse, BlogPostPayload, BlogPostResponse
from app.services.blog_cover_storage import (
    cover_endpoint_url,
    ensure_cover_file,
    find_cover_file,
)
from app.services.blog_service import BlogService

router = APIRouter(prefix="/blog", tags=["blog"])


def _public_cover_value(post: BlogPostRecord) -> str:
    cover = (post.cover_image or "").strip()
    if cover.startswith("http://") or cover.startswith("https://"):
        return cover
    if cover.startswith("data:") or cover == "__stored_cover__" or find_cover_file(post.id):
        return cover_endpoint_url(post.slug)
    return cover


def _response(post: BlogPostRecord, *, public_cover: bool = False) -> BlogPostResponse:
    cover = _public_cover_value(post) if public_cover else (post.cover_image or "")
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
    """Serve the article cover from disk (migrating legacy data-URLs once)."""
    try:
        post = service.get_by_slug(slug, published_only=True)
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog cover not found.") from error

    existing = find_cover_file(post.id)
    if existing is None:
        post = service.migrate_cover_if_needed(post)
        existing = ensure_cover_file(post.id, post.cover_image, slug=post.slug)

    if existing is not None and existing.is_file():
        mime = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }.get(existing.suffix.lower(), "image/jpeg")
        return FileResponse(
            path=existing,
            media_type=mime,
            headers={"Cache-Control": "public, max-age=604800, immutable"},
        )

    cover = (post.cover_image or "").strip()
    if cover.startswith("http://") or cover.startswith("https://"):
        return RedirectResponse(url=cover, status_code=302)

    raise HTTPException(status_code=404, detail="Blog cover not found.")


@router.get("/{slug}", response_model=BlogPostResponse)
def get_public_post(
    slug: str,
    service: BlogService = Depends(get_blog_service),
) -> BlogPostResponse:
    """Return one published post by slug."""
    try:
        post = service.get_by_slug(slug, published_only=True)
        post = service.migrate_cover_if_needed(post)
        return _response(post, public_cover=True)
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


@router.delete("/{post_id}", status_code=204, response_class=Response)
def delete_post(
    post_id: str,
    service: BlogService = Depends(get_blog_service),
    _: object = Depends(require_super_admin),
) -> Response:
    """Delete a blog article."""
    try:
        service.delete_post(post_id)
    except BlogPostNotFound as error:
        raise HTTPException(status_code=404, detail="Blog post not found.") from error
    return Response(status_code=204)
