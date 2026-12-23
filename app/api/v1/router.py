"""Aggregates every v1 endpoint router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    access,
    account,
    agreements,
    approvals,
    auth,
    blog,
    building_roles,
    building_wall,
    client_settings,
    clients,
    committee,
    contact,
    email_templates,
    management,
    health,
    insurance,
    invitations,
    legal,
    legal_settings,
    messages,
    notifications,
    periodic_minutes,
    periods,
    platform_settings,
    projects,
    recurring_topics,
    reports,
    seo,
    support,
    topic_categories,
    topic_exports,
    topics,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(access.router)
api_router.include_router(account.router)
api_router.include_router(client_settings.router)
api_router.include_router(blog.router)
api_router.include_router(seo.router)
api_router.include_router(clients.router)
api_router.include_router(contact.router)
api_router.include_router(committee.router)
api_router.include_router(periods.router)
api_router.include_router(projects.router)
api_router.include_router(reports.router)
api_router.include_router(management.router)
api_router.include_router(messages.router)
api_router.include_router(notifications.router)
api_router.include_router(legal.router)
api_router.include_router(legal_settings.router)
api_router.include_router(support.router)
api_router.include_router(building_wall.router)
api_router.include_router(platform_settings.router)
api_router.include_router(email_templates.router)
api_router.include_router(insurance.router)
api_router.include_router(invitations.router)
api_router.include_router(approvals.router)
api_router.include_router(topics.router)
api_router.include_router(recurring_topics.router)
api_router.include_router(topic_categories.router)
api_router.include_router(topic_exports.router)
api_router.include_router(building_roles.router)
api_router.include_router(agreements.router)
api_router.include_router(periodic_minutes.router)

