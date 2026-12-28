"""People who may be @mentioned in a topic opinion."""

from sqlalchemy.orm import Session

from app.domain.access import UserRecord
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository

RESIDENTIAL_MENTION_ROLES = frozenset({"committee", "client"})
MULTIFAMILY_MENTION_ROLES = frozenset({"owner", "property_manager", "client"})


def mention_roles_for_building(client_type: str | None) -> frozenset[str]:
    """Roles that can give opinions in this building type."""
    if (client_type or "").casefold() == "multifamily":
        return MULTIFAMILY_MENTION_ROLES
    return RESIDENTIAL_MENTION_ROLES


def list_opinion_mention_people(db: Session, client_id: str | None) -> list[UserRecord]:
    """Return active opinion authors for one building. Nobody else is included."""
    if not client_id:
        return []
    building = SqlClientRepository(db).get_client(client_id)
    client_type = ""
    if building is not None:
        client_type = building.client_type or building.client_type_id or ""
    allowed = mention_roles_for_building(client_type)
    access = SqlAccessRepository(db)
    roles = {role.id: role for role in access.list_roles()}
    people: list[UserRecord] = []
    for user in access.list_users():
        if user.client_id != client_id or user.account_closed_at:
            continue
        role = roles.get(user.role_id)
        if role is None or role.name.casefold() not in allowed:
            continue
        if "matters.comment" not in role.permissions:
            continue
        people.append(user)
    people.sort(key=lambda item: (item.full_name or "").casefold())
    return people
