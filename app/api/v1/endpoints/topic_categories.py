"""Multifamily topic categories and subcategories endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, require_permission
from app.core.database import get_db
from app.repositories.client_repository import SqlClientRepository
from app.schemas.topic_categories import (
    TopicCategoryListResponse,
    TopicCategoryNameRequest,
    TopicCategoryResponse,
    TopicSubcategoryResponse,
)
from app.services.multifamily_owner import is_multifamily_client
from app.services.topic_category_service import (
    CategoryInUse,
    DuplicateCategoryName,
    InvalidCategoryName,
    TopicCategoryNotFound,
    TopicCategoryService,
    TopicSubcategoryNotFound,
)

router = APIRouter(tags=["topic-categories"])


def _multifamily_client_id(actor: Actor, db: Session) -> str:
    """Require a multifamily building for topic categories."""
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client = SqlClientRepository(db).get_client(actor.client_id)
    if not is_multifamily_client(client):
        raise HTTPException(status_code=403, detail="Topic categories are available for Multifamily only.")
    return actor.client_id


def _raise_for(error: Exception) -> None:
    if isinstance(error, TopicCategoryNotFound):
        raise HTTPException(status_code=404, detail="Category not found.") from error
    if isinstance(error, TopicSubcategoryNotFound):
        raise HTTPException(status_code=404, detail="Subcategory not found.") from error
    if isinstance(error, DuplicateCategoryName):
        raise HTTPException(status_code=409, detail="That name is already used.") from error
    if isinstance(error, CategoryInUse):
        raise HTTPException(status_code=409, detail="Topics still use it.") from error
    if isinstance(error, InvalidCategoryName):
        raise HTTPException(status_code=422, detail="Name is required.") from error
    raise error


_ERRORS = (
    TopicCategoryNotFound,
    TopicSubcategoryNotFound,
    DuplicateCategoryName,
    CategoryInUse,
    InvalidCategoryName,
)


@router.get("/topic-categories", response_model=TopicCategoryListResponse)
def list_topic_categories(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> TopicCategoryListResponse:
    """List categories (with subcategories) of the signed-in multifamily building."""
    if "matters.create" not in actor.permissions and "matters.comment" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client_id = _multifamily_client_id(actor, db)
    items = TopicCategoryService(db).list_for_client(client_id)
    return TopicCategoryListResponse(items=items)


@router.post("/topic-categories", response_model=TopicCategoryResponse, status_code=201)
def create_topic_category(
    body: TopicCategoryNameRequest,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> TopicCategoryResponse:
    """Create a category in the building."""
    client_id = _multifamily_client_id(actor, db)
    try:
        item = TopicCategoryService(db).create_category(client_id, body.name)
    except _ERRORS as error:
        _raise_for(error)
    return TopicCategoryResponse(**item)


@router.patch("/topic-categories/{category_id}", status_code=204, response_class=Response)
def rename_topic_category(
    category_id: str,
    body: TopicCategoryNameRequest,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> Response:
    """Rename a category."""
    client_id = _multifamily_client_id(actor, db)
    try:
        TopicCategoryService(db).rename_category(client_id, category_id, body.name)
    except _ERRORS as error:
        _raise_for(error)
    return Response(status_code=204)


@router.delete("/topic-categories/{category_id}", status_code=204, response_class=Response)
def delete_topic_category(
    category_id: str,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a category no Tema uses, with its subcategories."""
    client_id = _multifamily_client_id(actor, db)
    try:
        TopicCategoryService(db).delete_category(client_id, category_id)
    except _ERRORS as error:
        _raise_for(error)
    return Response(status_code=204)


@router.post(
    "/topic-categories/{category_id}/subcategories",
    response_model=TopicSubcategoryResponse,
    status_code=201,
)
def create_topic_subcategory(
    category_id: str,
    body: TopicCategoryNameRequest,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> TopicSubcategoryResponse:
    """Create a subcategory inside a category."""
    client_id = _multifamily_client_id(actor, db)
    try:
        item = TopicCategoryService(db).create_subcategory(client_id, category_id, body.name)
    except _ERRORS as error:
        _raise_for(error)
    return TopicSubcategoryResponse(**item)


@router.patch("/topic-subcategories/{subcategory_id}", status_code=204, response_class=Response)
def rename_topic_subcategory(
    subcategory_id: str,
    body: TopicCategoryNameRequest,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> Response:
    """Rename a subcategory."""
    client_id = _multifamily_client_id(actor, db)
    try:
        TopicCategoryService(db).rename_subcategory(client_id, subcategory_id, body.name)
    except _ERRORS as error:
        _raise_for(error)
    return Response(status_code=204)


@router.delete("/topic-subcategories/{subcategory_id}", status_code=204, response_class=Response)
def delete_topic_subcategory(
    subcategory_id: str,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a subcategory no Tema uses."""
    client_id = _multifamily_client_id(actor, db)
    try:
        TopicCategoryService(db).delete_subcategory(client_id, subcategory_id)
    except _ERRORS as error:
        _raise_for(error)
    return Response(status_code=204)
