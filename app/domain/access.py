"""Access-control records shared by services and repositories."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModuleDefinition:
    """One product module and the functionalities it exposes."""

    key: str
    functionalities: tuple[str, ...]


@dataclass(frozen=True)
class ModuleRecord:
    """Catalog row read back from persistence."""

    key: str
    functionalities: tuple[str, ...]


@dataclass(frozen=True)
class RoleRecord:
    """A named set of permission keys."""

    id: str
    name: str
    system: bool
    permissions: frozenset[str]
    # Set for role types a multifamily building created for itself.
    client_id: str | None = None


@dataclass(frozen=True)
class UserRecord:
    """A person who can sign in and holds one role."""

    id: str
    full_name: str
    email: str
    password_hash: str
    role_id: str
    client_id: str | None = None
    period_id: str | None = None
    floor_number: str | None = None
    apartment_number: str | None = None
    # UTC ISO instant when the owner closed the account. Set means the user cannot sign in.
    account_closed_at: str | None = None
    # True when an admin issued a temporary password that must be replaced on first sign-in.
    must_change_password: bool = False
    # One-time token for self-registration email activation. Set means login is blocked.
    activation_token: str | None = None
    # One-time forgot-password token from the recovery email.
    password_reset_token: str | None = None
    # UTC ISO instant when the password-reset token stops being valid.
    password_reset_expires_at: str | None = None
    # Optional profile photo as a data URL (or empty).
    avatar_url: str = ""
    # Chilean RUT for the person (normalized BODY-DV).
    rut: str = ""


@dataclass(frozen=True)
class ClientTypeRecord:
    """Catalog row for residential / multifamily (and future) client kinds."""

    client_type_id: str
    client_type: str
    created_at: str | None = None
    updated_at: str | None = None


@dataclass(frozen=True)
class ClientRecord:
    """A building client managed by the platform super admin."""

    id: str
    name: str
    admin_user_id: str
    address: str = ""
    responsible_name: str = ""
    license_starts_at: str | None = None
    license_ends_at: str | None = None
    logo_url: str = ""
    # Chilean RUT of the building / community (normalized BODY-DV).
    building_rut: str = ""
    client_type_id: str = "residential"
    client_type: str = "residential"



class RoleNotFound(Exception):
    """Raised when a role id does not exist."""


class DuplicateRoleName(Exception):
    """Raised when a role name is already taken."""


class UnknownPermission(Exception):
    """Raised when a module or functionality is not in the catalog."""


class ProtectedRole(Exception):
    """Raised when a system or starter role cannot be changed or removed."""


class RoleInUse(Exception):
    """Raised when a role still has users assigned."""


class DuplicateEmail(Exception):
    """Raised when an email is already registered."""


class UnknownRole(Exception):
    """Raised when a user is assigned a missing role."""


class UserNotFound(Exception):
    """Raised when a user id does not exist."""


class ProtectedUser(Exception):
    """Raised when the seeded super admin would be removed."""


class BuildingRoleOccupied(Exception):
    """Raised when the building already has its single administrator or caretaker."""


# One active account of each of these roles per building.
SINGLETON_BUILDING_ROLES = frozenset({"administrator", "caretaker"})


def permission_key(module_key: str, functionality_key: str) -> str:
    """Build the stable key stored for one checkbox."""
    return f"{module_key}.{functionality_key}"
