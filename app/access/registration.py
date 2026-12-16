"""Registers the modules that exist in the product today.

Add a module here when its functionalities are implemented.
Startup syncs this registry into MySQL, and the admin matrix reads it back.
"""

from app.core.access_catalog import access_catalog
from app.domain.access import ModuleDefinition


def register_builtin_modules() -> None:
    """Register the modules shipped with this build."""
    if access_catalog.modules():
        return
    access_catalog.register(
        ModuleDefinition(key="users", functionalities=("view", "create", "delete")),
    )
    access_catalog.register(
        ModuleDefinition(key="roles", functionalities=("view", "create", "update", "delete")),
    )
    # update/delete are super-admin only and stay out of the role matrix.
    access_catalog.register(ModuleDefinition(key="clients", functionalities=("view", "create")))
    access_catalog.register(ModuleDefinition(key="agreements", functionalities=("view", "vote")))
    access_catalog.register(ModuleDefinition(key="matters", functionalities=("create", "comment")))
    access_catalog.register(ModuleDefinition(key="tasks", functionalities=("assign",)))
    access_catalog.register(ModuleDefinition(key="progress", functionalities=("view", "update")))
    access_catalog.register(ModuleDefinition(key="documents", functionalities=("view",)))
    access_catalog.register(ModuleDefinition(key="notifications", functionalities=("receive",)))
    access_catalog.register(
        ModuleDefinition(
            key="management",
            functionalities=("view", "create", "reply", "update", "approve_import"),
        ),
    )
    access_catalog.register(
        ModuleDefinition(
            key="messages",
            functionalities=("view", "create", "update", "delete", "manage"),
        ),
    )
    # see = sidebar tip (resident). view = open/create cases (client/committee).
    # reply/update = counsel Casos board (open, message, finish).
    access_catalog.register(
        ModuleDefinition(key="legal", functionalities=("see", "view", "reply", "update")),
    )
    access_catalog.register(
        ModuleDefinition(key="support", functionalities=("view", "create", "reply")),
    )
    # Multifamily owner approvals DataTable (renewals, repairs, expenses).
    access_catalog.register(
        ModuleDefinition(key="approvals", functionalities=("view",)),
    )


register_builtin_modules()
