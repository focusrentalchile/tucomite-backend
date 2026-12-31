"""MySQL engine, sessions, and schema bootstrap.

Local connection uses user ``root`` with an empty password.
"""

import re

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

_DATABASE_NAME = re.compile(r"^[A-Za-z0-9_]+$")


class Base(DeclarativeBase):
    """Declarative base for every MySQL model."""


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def create_database() -> None:
    """Create the application database when it does not exist yet."""
    database_name = settings.database_url.rsplit("/", 1)[-1].split("?", 1)[0]
    if not _DATABASE_NAME.fullmatch(database_name):
        raise ValueError("Database name must contain only letters, numbers, and underscores.")
    server_url = settings.database_url.rsplit("/", 1)[0]
    server = create_engine(server_url, pool_pre_ping=True)
    with server.connect() as connection:
        connection.execute(
            text(
                f"CREATE DATABASE IF NOT EXISTS `{database_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            ),
        )
        connection.commit()
    server.dispose()


def init_database() -> None:
    """Create the database, tables, catalog rows, and the super admin."""
    from app.access import registration  # noqa: F401
    from app.core.access_catalog import access_catalog
    from app.models import access as access_models  # noqa: F401
    from app.models import blog as blog_models  # noqa: F401
    from app.models import contact as contact_models  # noqa: F401
    from app.models import committee as committee_models  # noqa: F401
    from app.models import periods as period_models  # noqa: F401
    from app.models import projects as project_models  # noqa: F401
    from app.models import legal as legal_models  # noqa: F401
    from app.models import management as management_models  # noqa: F401
    from app.models import messages as message_models  # noqa: F401
    from app.models import notifications as notification_models  # noqa: F401
    from app.models import support as support_models  # noqa: F401
    from app.models import building_wall as building_wall_models  # noqa: F401
    from app.models import email_templates as email_template_models  # noqa: F401
    from app.models import invitations as invitation_models  # noqa: F401
    from app.models import invitation_reminders as invitation_reminder_models  # noqa: F401
    from app.models import topic_mention_notices as topic_mention_notice_models  # noqa: F401
    from app.models import approval_categories as approval_category_models  # noqa: F401
    from app.models import approvals as approval_models  # noqa: F401
    from app.models import recurring_topics as recurring_topic_models  # noqa: F401
    from app.models import topics as topic_models  # noqa: F401
    from app.models import topic_categories as topic_category_models  # noqa: F401
    from app.models import agreements as agreement_models  # noqa: F401 — required for create_all
    from app.models import client_settings as client_settings_models  # noqa: F401
    from app.models import client_types as client_types_models  # noqa: F401
    from app.models import account as account_models  # noqa: F401
    from app.models import platform_settings as platform_settings_models  # noqa: F401
    from app.models import legal_settings as legal_settings_models  # noqa: F401
    from app.repositories.access_repository import SqlAccessRepository
    from app.repositories.message_repository import SqlMessageRepository
    from app.repositories.support_repository import SqlSupportRepository
    from app.repositories.topic_repository import SqlTopicRepository
    from app.services.access_bootstrap import bootstrap_access
    from app.services.topic_service import ensure_topic_priorities, ensure_topic_statuses

    create_database()
        # Local schema catch-up when columns were added after the first create_all.
    with engine.begin() as connection:
        has_priority = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'topics' AND COLUMN_NAME = 'priority_id'"
            ),
        ).scalar()
        if not has_priority:
            connection.execute(text("DROP TABLE IF EXISTS `topic_votes`"))
            connection.execute(text("DROP TABLE IF EXISTS `topics`"))
        has_client_id = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'client_id'"
            ),
        ).scalar()
        if not has_client_id:
            users_exist = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'"
                ),
            ).scalar()
            if users_exist:
                connection.execute(text("ALTER TABLE `users` ADD COLUMN `client_id` VARCHAR(36) NULL"))
        clients_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'clients'"
            ),
        ).scalar()
        if clients_exist:
            has_license_start = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'clients' AND COLUMN_NAME = 'license_starts_at'"
                ),
            ).scalar()
            if not has_license_start:
                connection.execute(text("ALTER TABLE `clients` ADD COLUMN `license_starts_at` DATE NULL"))
                connection.execute(text("ALTER TABLE `clients` ADD COLUMN `license_ends_at` DATE NULL"))
            for column, ddl in (
                ("address", "ALTER TABLE `clients` ADD COLUMN `address` VARCHAR(255) NOT NULL DEFAULT ''"),
                (
                    "responsible_name",
                    "ALTER TABLE `clients` ADD COLUMN `responsible_name` VARCHAR(160) NOT NULL DEFAULT ''",
                ),
                (
                    "logo_url",
                    "ALTER TABLE `clients` ADD COLUMN `logo_url` MEDIUMTEXT NULL",
                ),
                (
                    "building_rut",
                    "ALTER TABLE `clients` ADD COLUMN `building_rut` VARCHAR(20) NOT NULL DEFAULT ''",
                ),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'clients' AND COLUMN_NAME = '{column}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
            client_types_exist = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'client_types'"
                ),
            ).scalar()
            if not client_types_exist:
                connection.execute(
                    text(
                        "CREATE TABLE `client_types` ("
                        "`client_type_id` VARCHAR(36) NOT NULL, "
                        "`client_type` VARCHAR(80) NOT NULL, "
                        "`created_at` DATETIME NULL, "
                        "`updated_at` DATETIME NULL, "
                        "PRIMARY KEY (`client_type_id`), "
                        "UNIQUE KEY `uq_client_types_client_type` (`client_type`)"
                        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                    ),
                )
            connection.execute(
                text(
                    "INSERT IGNORE INTO `client_types` "
                    "(`client_type_id`, `client_type`, `created_at`, `updated_at`) VALUES "
                    "('residential', 'residential', UTC_TIMESTAMP(), UTC_TIMESTAMP()), "
                    "('multifamily', 'multifamily', UTC_TIMESTAMP(), UTC_TIMESTAMP())"
                ),
            )
            has_client_type_id = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'clients' AND COLUMN_NAME = 'client_type_id'"
                ),
            ).scalar()
            if not has_client_type_id:
                connection.execute(
                    text(
                        "ALTER TABLE `clients` "
                        "ADD COLUMN `client_type_id` VARCHAR(36) NOT NULL DEFAULT 'residential'"
                    ),
                )
                connection.execute(
                    text("UPDATE `clients` SET `client_type_id` = 'residential' WHERE `client_type_id` IS NULL OR `client_type_id` = ''"),
                )
            has_client_type_fk = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'clients' "
                    "AND CONSTRAINT_NAME = 'fk_clients_client_type_id' "
                    "AND CONSTRAINT_TYPE = 'FOREIGN KEY'"
                ),
            ).scalar()
            if not has_client_type_fk:
                try:
                    connection.execute(
                        text(
                            "ALTER TABLE `clients` "
                            "ADD CONSTRAINT `fk_clients_client_type_id` "
                            "FOREIGN KEY (`client_type_id`) REFERENCES `client_types` (`client_type_id`)"
                        ),
                    )
                except Exception:
                    # Older MySQL / partial deploys: column still works without the named FK.
                    pass
            has_client_type_index = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'clients' AND INDEX_NAME = 'ix_clients_client_type_id'"
                ),
            ).scalar()
            if not has_client_type_index:
                try:
                    connection.execute(
                        text("CREATE INDEX `ix_clients_client_type_id` ON `clients` (`client_type_id`)"),
                    )
                except Exception:
                    pass
        invitations_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'invitations'"
            ),
        ).scalar()
        if invitations_exist:
            has_invite_client_type = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'invitations' AND COLUMN_NAME = 'client_type_id'"
                ),
            ).scalar()
            if not has_invite_client_type:
                connection.execute(
                    text(
                        "ALTER TABLE `invitations` "
                        "ADD COLUMN `client_type_id` VARCHAR(36) NULL DEFAULT 'residential'"
                    ),
                )
                connection.execute(
                    text(
                        "UPDATE `invitations` SET `client_type_id` = 'residential' "
                        "WHERE `kind` = 'platform' AND (`client_type_id` IS NULL OR `client_type_id` = '')"
                    ),
                )
        # Multifamily approvals: categories + slim approvals table (id, title, description, category_id).
        approval_categories_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'approval_categories'"
            ),
        ).scalar()
        if not approval_categories_exist:
            connection.execute(
                text(
                    "CREATE TABLE `approval_categories` ("
                    "`category_id` VARCHAR(36) NOT NULL, "
                    "`category` VARCHAR(80) NOT NULL, "
                    "`created_at` DATETIME NULL, "
                    "`updated_at` DATETIME NULL, "
                    "PRIMARY KEY (`category_id`), "
                    "UNIQUE KEY `uq_approval_categories_category` (`category`)"
                    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                ),
            )
        connection.execute(
            text(
                "INSERT IGNORE INTO `approval_categories` "
                "(`category_id`, `category`, `created_at`, `updated_at`) VALUES "
                "('price', 'price', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3)), "
                "('expense', 'expense', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3)), "
                "('collection', 'collection', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3)), "
                "('rotation', 'rotation', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3)), "
                "('maintenance', 'maintenance', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3))"
            ),
        )
        approvals_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'approvals'"
            ),
        ).scalar()
        if approvals_exist:
            has_category_id = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'approvals' AND COLUMN_NAME = 'category_id'"
                ),
            ).scalar()
            if not has_category_id:
                # Early scaffold used unit_code/approval_type; rebuild for the final shape.
                connection.execute(text("DROP TABLE `approvals`"))
                approvals_exist = 0
        if not approvals_exist:
            connection.execute(
                text(
                    "CREATE TABLE `approvals` ("
                    "`approval_id` VARCHAR(36) NOT NULL, "
                    "`client_id` VARCHAR(36) NOT NULL, "
                    "`category_id` VARCHAR(36) NOT NULL, "
                    "`title` VARCHAR(200) NOT NULL, "
                    "`description` TEXT NOT NULL, "
                    "`status` VARCHAR(20) NOT NULL DEFAULT 'pending', "
                    "`topic_id` VARCHAR(36) NULL, "
                    "`created_at` DATETIME NOT NULL, "
                    "`updated_at` DATETIME NOT NULL, "
                    "PRIMARY KEY (`approval_id`), "
                    "KEY `ix_approvals_client_id` (`client_id`), "
                    "KEY `ix_approvals_category_id` (`category_id`), "
                    "KEY `ix_approvals_topic_id` (`topic_id`)"
                    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                ),
            )
        else:
            has_description = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'approvals' AND COLUMN_NAME = 'description'"
                ),
            ).scalar()
            if not has_description:
                connection.execute(
                    text(
                        "ALTER TABLE `approvals` "
                        "ADD COLUMN `description` TEXT NOT NULL"
                    ),
                )
            has_status = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'approvals' AND COLUMN_NAME = 'status'"
                ),
            ).scalar()
            if not has_status:
                connection.execute(
                    text(
                        "ALTER TABLE `approvals` "
                        "ADD COLUMN `status` VARCHAR(20) NOT NULL DEFAULT 'pending'"
                    ),
                )
            has_topic_id = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'approvals' AND COLUMN_NAME = 'topic_id'"
                ),
            ).scalar()
            if not has_topic_id:
                connection.execute(
                    text(
                        "ALTER TABLE `approvals` "
                        "ADD COLUMN `topic_id` VARCHAR(36) NULL, "
                        "ADD KEY `ix_approvals_topic_id` (`topic_id`)"
                    ),
                )
            has_rejection_reason = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'approvals' AND COLUMN_NAME = 'rejection_reason'"
                ),
            ).scalar()
            if not has_rejection_reason:
                connection.execute(
                    text(
                        "ALTER TABLE `approvals` "
                        "ADD COLUMN `rejection_reason` TEXT NULL"
                    ),
                )
        blog_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'blog_posts'"
            ),
        ).scalar()
        if blog_exist:
            description_type = connection.execute(
                text(
                    "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'blog_posts' AND COLUMN_NAME = 'description'"
                ),
            ).scalar()
            if description_type and str(description_type).lower() != "text":
                connection.execute(text("ALTER TABLE `blog_posts` MODIFY COLUMN `description` TEXT NOT NULL"))
            cover_type = connection.execute(
                text(
                    "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'blog_posts' AND COLUMN_NAME = 'cover_image'"
                ),
            ).scalar()
            if cover_type and str(cover_type).lower() != "mediumtext":
                connection.execute(
                    text("ALTER TABLE `blog_posts` MODIFY COLUMN `cover_image` MEDIUMTEXT NOT NULL"),
                )
            for column, ddl in (
                ("seo_title", "ALTER TABLE `blog_posts` ADD COLUMN `seo_title` VARCHAR(200) NOT NULL DEFAULT ''"),
                ("cover_alt", "ALTER TABLE `blog_posts` ADD COLUMN `cover_alt` VARCHAR(200) NOT NULL DEFAULT ''"),
                ("category", "ALTER TABLE `blog_posts` ADD COLUMN `category` VARCHAR(80) NOT NULL DEFAULT ''"),
                ("author", "ALTER TABLE `blog_posts` ADD COLUMN `author` VARCHAR(120) NOT NULL DEFAULT ''"),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'blog_posts' AND COLUMN_NAME = '{column}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
        topics_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'topics'"
            ),
        ).scalar()
        if topics_exist:
            for column, ddl in (
                ("assignee_user_id", "ALTER TABLE `topics` ADD COLUMN `assignee_user_id` VARCHAR(36) NULL"),
                ("start_date", "ALTER TABLE `topics` ADD COLUMN `start_date` DATE NULL"),
                ("due_date", "ALTER TABLE `topics` ADD COLUMN `due_date` DATE NULL"),
                ("created_at", "ALTER TABLE `topics` ADD COLUMN `created_at` DATETIME NULL"),
                ("closed_at", "ALTER TABLE `topics` ADD COLUMN `closed_at` DATETIME NULL"),
                ("period_id", "ALTER TABLE `topics` ADD COLUMN `period_id` VARCHAR(36) NULL"),
                ("completion_note", "ALTER TABLE `topics` ADD COLUMN `completion_note` VARCHAR(500) NULL"),
                (
                    "completion_submitted_at",
                    "ALTER TABLE `topics` ADD COLUMN `completion_submitted_at` DATETIME NULL",
                ),
                (
                    "completion_round",
                    "ALTER TABLE `topics` ADD COLUMN `completion_round` INT NOT NULL DEFAULT 1",
                ),
                (
                    "completion_rounds_json",
                    "ALTER TABLE `topics` ADD COLUMN `completion_rounds_json` TEXT NULL",
                ),
                (
                    "status_entered_at",
                    "ALTER TABLE `topics` ADD COLUMN `status_entered_at` DATETIME NULL",
                ),
                (
                    "deleted_at",
                    "ALTER TABLE `topics` ADD COLUMN `deleted_at` DATETIME NULL",
                ),
                (
                    "subcategory_id",
                    "ALTER TABLE `topics` ADD COLUMN `subcategory_id` VARCHAR(36) NULL",
                ),
                (
                    "created_by_user_id",
                    "ALTER TABLE `topics` ADD COLUMN `created_by_user_id` VARCHAR(36) NULL",
                ),
                (
                    "participant_user_ids_json",
                    "ALTER TABLE `topics` ADD COLUMN `participant_user_ids_json` TEXT NULL",
                ),
                (
                    "rejection_reason",
                    "ALTER TABLE `topics` ADD COLUMN `rejection_reason` TEXT NULL",
                ),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'topics' AND COLUMN_NAME = '{column}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
            rounds_json_type = connection.execute(
                text(
                    "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topics' AND COLUMN_NAME = 'completion_rounds_json'"
                ),
            ).scalar()
            if rounds_json_type and str(rounds_json_type).lower() == "text":
                connection.execute(
                    text(
                        "ALTER TABLE `topics` MODIFY COLUMN `completion_rounds_json` MEDIUMTEXT NULL"
                    ),
                )
        confirmations_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'topic_confirmations'"
            ),
        ).scalar()
        if confirmations_exist:
            for column, ddl in (
                (
                    "choice",
                    "ALTER TABLE `topic_confirmations` ADD COLUMN `choice` "
                    "VARCHAR(8) NOT NULL DEFAULT 'yes'",
                ),
                (
                    "reason",
                    "ALTER TABLE `topic_confirmations` ADD COLUMN `reason` VARCHAR(500) NULL",
                ),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'topic_confirmations' AND COLUMN_NAME = '{column}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
        users_exist_for_period = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'"
            ),
        ).scalar()
        if users_exist_for_period:
            has_user_period = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'period_id'"
                ),
            ).scalar()
            if not has_user_period:
                connection.execute(text("ALTER TABLE `users` ADD COLUMN `period_id` VARCHAR(36) NULL"))
            has_apartment = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'apartment_number'"
                ),
            ).scalar()
            if not has_apartment:
                connection.execute(
                    text("ALTER TABLE `users` ADD COLUMN `apartment_number` VARCHAR(40) NULL"),
                )
            has_floor = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'floor_number'"
                ),
            ).scalar()
            if not has_floor:
                connection.execute(
                    text("ALTER TABLE `users` ADD COLUMN `floor_number` VARCHAR(40) NULL"),
                )
            has_account_closed = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'account_closed_at'"
                ),
            ).scalar()
            if not has_account_closed:
                connection.execute(
                    text("ALTER TABLE `users` ADD COLUMN `account_closed_at` DATETIME NULL"),
                )
            has_must_change = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'must_change_password'"
                ),
            ).scalar()
            if not has_must_change:
                connection.execute(
                    text(
                        "ALTER TABLE `users` ADD COLUMN `must_change_password` "
                        "TINYINT(1) NOT NULL DEFAULT 0"
                    ),
                )
            has_activation_token = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'activation_token'"
                ),
            ).scalar()
            if not has_activation_token:
                connection.execute(
                    text(
                        "ALTER TABLE `users` ADD COLUMN `activation_token` "
                        "VARCHAR(128) NULL"
                    ),
                )
                connection.execute(
                    text(
                        "CREATE UNIQUE INDEX `ix_users_activation_token` "
                        "ON `users` (`activation_token`)"
                    ),
                )
            has_password_reset_token = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'password_reset_token'"
                ),
            ).scalar()
            if not has_password_reset_token:
                connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN password_reset_token "
                        "VARCHAR(128) NULL"
                    ),
                )
                connection.execute(
                    text(
                        "CREATE UNIQUE INDEX ix_users_password_reset_token "
                        "ON users (password_reset_token)"
                    ),
                )
            has_password_reset_expires = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'password_reset_expires_at'"
                ),
            ).scalar()
            if not has_password_reset_expires:
                connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN password_reset_expires_at "
                        "DATETIME NULL"
                    ),
                )
            has_avatar = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'avatar_url'"
                ),
            ).scalar()
            if not has_avatar:
                connection.execute(
                    text("ALTER TABLE `users` ADD COLUMN `avatar_url` MEDIUMTEXT NULL"),
                )
            has_rut = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'rut'"
                ),
            ).scalar()
            if not has_rut:
                connection.execute(
                    text("ALTER TABLE `users` ADD COLUMN `rut` VARCHAR(20) NOT NULL DEFAULT ''"),
                )
        from app.repositories.management_repository import ensure_management_schema

        ensure_management_schema(connection)
        _migrate_recurring_id(connection)
        projects_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'projects'"
            ),
        ).scalar()
        if projects_exist:
            has_project_created = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'projects' AND COLUMN_NAME = 'created_at'"
                ),
            ).scalar()
            if not has_project_created:
                connection.execute(
                    text("ALTER TABLE `projects` ADD COLUMN `created_at` DATETIME NULL"),
                )
                connection.execute(
                    text("UPDATE `projects` SET `created_at` = UTC_TIMESTAMP() WHERE `created_at` IS NULL"),
                )
            has_project_due = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'projects' AND COLUMN_NAME = 'due_date'"
                ),
            ).scalar()
            if not has_project_due:
                connection.execute(text("ALTER TABLE `projects` ADD COLUMN `due_date` DATE NULL"))
        periods_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'periods'"
            ),
        ).scalar()
        if periods_exist:
            has_period_client = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'periods' AND COLUMN_NAME = 'client_id'"
                ),
            ).scalar()
            if not has_period_client:
                connection.execute(
                    text("ALTER TABLE `periods` ADD COLUMN `client_id` VARCHAR(36) NULL"),
                )
            has_period_client_index = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'periods' AND INDEX_NAME = 'ix_periods_client_id'"
                ),
            ).scalar()
            if not has_period_client_index:
                connection.execute(
                    text("CREATE INDEX `ix_periods_client_id` ON `periods` (`client_id`)"),
                )
        legal_cases_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'legal_cases'"
            ),
        ).scalar()
        if legal_cases_exist:
            has_legal_status = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'legal_cases' AND COLUMN_NAME = 'status'"
                ),
            ).scalar()
            if has_legal_status:
                has_legal_status_index = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.STATISTICS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        "AND TABLE_NAME = 'legal_cases' AND INDEX_NAME = 'ix_legal_cases_status'"
                    ),
                ).scalar()
                if has_legal_status_index:
                    connection.execute(text("DROP INDEX `ix_legal_cases_status` ON `legal_cases`"))
                connection.execute(text("ALTER TABLE `legal_cases` DROP COLUMN `status`"))
            has_attachment_message_id = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'legal_case_attachments' AND COLUMN_NAME = 'message_id'"
                ),
            ).scalar()
            if not has_attachment_message_id:
                connection.execute(
                    text(
                        "ALTER TABLE `legal_case_attachments` "
                        "ADD COLUMN `message_id` VARCHAR(36) NULL"
                    ),
                )
                connection.execute(
                    text(
                        "CREATE INDEX `ix_legal_case_attachments_message_id` "
                        "ON `legal_case_attachments` (`message_id`)"
                    ),
                )
            has_legal_message_audio = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'legal_case_messages' AND COLUMN_NAME = 'audio_url'"
                ),
            ).scalar()
            if not has_legal_message_audio:
                connection.execute(
                    text(
                        "ALTER TABLE `legal_case_messages` "
                        "ADD COLUMN `audio_url` MEDIUMTEXT NULL, "
                        "ADD COLUMN `audio_duration_ms` INT NULL"
                    ),
                )
        topics_exist = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'topics'"
            ),
        ).scalar()
        if topics_exist:
            for column_name, ddl in (
                (
                    "vote_type",
                    "ALTER TABLE `topics` ADD COLUMN `vote_type` VARCHAR(16) NOT NULL DEFAULT 'yes_no'",
                ),
                (
                    "vote_options_json",
                    "ALTER TABLE `topics` ADD COLUMN `vote_options_json` TEXT NULL",
                ),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'topics' AND COLUMN_NAME = '{column_name}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
            for column_name, ddl in (
                ("client_id", "ALTER TABLE `topics` ADD COLUMN `client_id` VARCHAR(36) NULL"),
                ("voting_starts_at", "ALTER TABLE `topics` ADD COLUMN `voting_starts_at` DATETIME NULL"),
                ("voting_ends_at", "ALTER TABLE `topics` ADD COLUMN `voting_ends_at` DATETIME NULL"),
                (
                    "no_consensus_notified_at",
                    "ALTER TABLE `topics` ADD COLUMN `no_consensus_notified_at` DATETIME NULL",
                ),
            ):
                has_column = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        f"AND TABLE_NAME = 'topics' AND COLUMN_NAME = '{column_name}'"
                    ),
                ).scalar()
                if not has_column:
                    connection.execute(text(ddl))
            has_topic_client_index = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topics' AND INDEX_NAME = 'ix_topics_client_id'"
                ),
            ).scalar()
            if not has_topic_client_index:
                connection.execute(text("CREATE INDEX `ix_topics_client_id` ON `topics` (`client_id`)"))
            settings_exist = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'client_settings'"
                ),
            ).scalar()
            if settings_exist:
                has_consensus_days = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        "AND TABLE_NAME = 'client_settings' "
                        "AND COLUMN_NAME = 'consensus_grace_days'"
                    ),
                ).scalar()
                if not has_consensus_days:
                    connection.execute(
                        text(
                            "ALTER TABLE `client_settings` "
                            "ADD COLUMN `consensus_grace_days` INT NOT NULL DEFAULT 5"
                        ),
                    )
            agreements_exist = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'agreements'"
                ),
            ).scalar()
            if agreements_exist:
                pdf_column_type = connection.execute(
                    text(
                        "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        "AND TABLE_NAME = 'agreements' AND COLUMN_NAME = 'pdf_bytes'"
                    ),
                ).scalar()
                # Branded minutes with logo are >64 KiB; plain BLOB rejects the insert.
                if pdf_column_type and str(pdf_column_type).lower() == "blob":
                    connection.execute(
                        text("ALTER TABLE `agreements` MODIFY COLUMN `pdf_bytes` LONGBLOB NOT NULL"),
                    )
                has_folio = connection.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        "AND TABLE_NAME = 'agreements' AND COLUMN_NAME = 'folio'"
                    ),
                ).scalar()
                if not has_folio:
                    connection.execute(
                        text(
                            "ALTER TABLE `agreements` "
                            "ADD COLUMN `folio` INT NOT NULL DEFAULT 0"
                        ),
                    )
                    # Correlative per building by creation order.
                    connection.execute(
                        text(
                            "UPDATE `agreements` a "
                            "JOIN ("
                            "  SELECT id, ROW_NUMBER() OVER ("
                            "    PARTITION BY COALESCE(client_id, '') "
                            "    ORDER BY created_at ASC, id ASC"
                            "  ) AS rn "
                            "  FROM `agreements`"
                            ") ranked ON ranked.id = a.id "
                            "SET a.folio = ranked.rn "
                            "WHERE a.folio = 0 OR a.folio IS NULL"
                        ),
                    )
            if periods_exist:
                # Backfill: topics created before the column belong to their period's building.
                connection.execute(
                    text(
                        "UPDATE `topics` t INNER JOIN `periods` p ON p.id = t.period_id "
                        "SET t.client_id = p.client_id "
                        "WHERE t.client_id IS NULL AND p.client_id IS NOT NULL"
                    ),
                )
            vote_choice_len = connection.execute(
                text(
                    "SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topic_votes' AND COLUMN_NAME = 'choice'"
                ),
            ).scalar()
            if vote_choice_len is not None and int(vote_choice_len) < 36:
                connection.execute(
                    text("ALTER TABLE `topic_votes` MODIFY COLUMN `choice` VARCHAR(36) NOT NULL"),
                )
            has_opinion_author_unique = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topic_opinions' "
                    "AND INDEX_NAME = 'uq_topic_opinions_author'"
                ),
            ).scalar()
            if has_opinion_author_unique:
                connection.execute(text("ALTER TABLE `topic_opinions` DROP INDEX `uq_topic_opinions_author`"))
            has_reply_to = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topic_opinions' "
                    "AND COLUMN_NAME = 'reply_to_opinion_id'"
                ),
            ).scalar()
            if not has_reply_to:
                connection.execute(
                    text(
                        "ALTER TABLE `topic_opinions` "
                        "ADD COLUMN `reply_to_opinion_id` VARCHAR(36) NULL"
                    ),
                )
            has_opinion_audio = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'topic_opinions' "
                    "AND COLUMN_NAME = 'audio_url'"
                ),
            ).scalar()
            if not has_opinion_audio:
                connection.execute(
                    text(
                        "ALTER TABLE `topic_opinions` "
                        "ADD COLUMN `audio_url` MEDIUMTEXT NULL, "
                        "ADD COLUMN `audio_duration_ms` INT NULL"
                    ),
                )
            users_exist = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'"
                ),
            ).scalar()
            if users_exist:
                # Best-effort: never block API boot if index rename/create fails
                # (duplicate historical emails or unexpected index names).
                try:
                    unique_email_indexes = connection.execute(
                        text(
                            "SELECT INDEX_NAME FROM information_schema.STATISTICS "
                            "WHERE TABLE_SCHEMA = DATABASE() "
                            "AND TABLE_NAME = 'users' AND COLUMN_NAME = 'email' "
                            "AND NON_UNIQUE = 0 AND INDEX_NAME <> 'PRIMARY'"
                        ),
                    ).scalars().all()
                    for index_name in unique_email_indexes:
                        if index_name == "uq_users_client_email":
                            continue
                        connection.execute(text(f"ALTER TABLE `users` DROP INDEX `{index_name}`"))
                    has_client_email_unique = connection.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.STATISTICS "
                            "WHERE TABLE_SCHEMA = DATABASE() "
                            "AND TABLE_NAME = 'users' AND INDEX_NAME = 'uq_users_client_email'"
                        ),
                    ).scalar()
                    if not has_client_email_unique:
                        connection.execute(
                            text(
                                "CREATE UNIQUE INDEX `uq_users_client_email` "
                                "ON `users` (`client_id`, `email`)"
                            ),
                        )
                except Exception:
                    # App-level checks already scope email uniqueness by building.
                    pass
    with engine.begin() as connection:
        _migrate_roles_scope(connection)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        from app.repositories.client_repository import SqlClientRepository
        from app.repositories.client_type_repository import SqlClientTypeRepository

        bootstrap_access(SqlAccessRepository(session), access_catalog, SqlClientRepository(session))
        from app.repositories.approval_category_repository import SqlApprovalCategoryRepository

        SqlClientTypeRepository(session).ensure_default_types()
        SqlApprovalCategoryRepository(session).ensure_default_categories()
        ensure_topic_statuses(SqlTopicRepository(session))
        ensure_topic_priorities(session)
        SqlMessageRepository(session).ensure_default_types()
        support_repo = SqlSupportRepository(session)
        support_repo.ensure_default_types()
        support_repo.ensure_default_statuses()
        session.commit()
        from app.services.topic_category_service import TopicCategoryService

        TopicCategoryService(session).migrate_default_catalog()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    return bool(
        connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = :table_name AND COLUMN_NAME = :column_name"
            ),
            {"table_name": table_name, "column_name": column_name},
        ).scalar()
    )


def _table_exists(connection, table_name: str) -> bool:
    return bool(
        connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table_name"
            ),
            {"table_name": table_name},
        ).scalar()
    )


def _migrate_roles_scope(connection) -> None:
    """Add roles.client_id and drop the global unique name so buildings can reuse names."""
    if not _table_exists(connection, "roles"):
        return
    if not _column_exists(connection, "roles", "client_id"):
        connection.execute(text("ALTER TABLE `roles` ADD COLUMN `client_id` VARCHAR(36) NULL"))
        connection.execute(text("CREATE INDEX `ix_roles_client_id` ON `roles` (`client_id`)"))
    unique_name_indexes = connection.execute(
        text(
            "SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'roles' "
            "AND COLUMN_NAME = 'name' AND NON_UNIQUE = 0 AND INDEX_NAME <> 'PRIMARY'"
        ),
    ).scalars().all()
    for index_name in unique_name_indexes:
        connection.execute(text(f"ALTER TABLE `roles` DROP INDEX `{index_name}`"))


def _migrate_recurring_id(connection) -> None:
    """Replace the UUID recurring_topic_id with numeric recurring_id."""
    if not _table_exists(connection, "recurring_topics"):
        return
    if not _column_exists(connection, "recurring_topics", "recurring_topic_id"):
        return
    if not _column_exists(connection, "recurring_topics", "recurring_id"):
        connection.execute(
            text("ALTER TABLE `recurring_topics` ADD COLUMN `recurring_id` INT NULL"),
        )
    connection.execute(
        text(
            "SET @recurring_number := "
            "(SELECT COALESCE(MAX(`recurring_id`), 0) FROM `recurring_topics`)"
        ),
    )
    connection.execute(
        text(
            "UPDATE `recurring_topics` "
            "SET `recurring_id` = (@recurring_number := @recurring_number + 1) "
            "WHERE `recurring_id` IS NULL "
            "ORDER BY `created_at`, `recurring_topic_id`"
        ),
    )

    occurrences_exist = _table_exists(connection, "recurring_topic_occurrences")
    if occurrences_exist and _column_exists(
        connection,
        "recurring_topic_occurrences",
        "recurring_topic_id",
    ):
        if not _column_exists(connection, "recurring_topic_occurrences", "recurring_id"):
            connection.execute(
                text("ALTER TABLE `recurring_topic_occurrences` ADD COLUMN `recurring_id` INT NULL"),
            )
        connection.execute(
            text(
                "UPDATE `recurring_topic_occurrences` o "
                "INNER JOIN `recurring_topics` t "
                "ON t.`recurring_topic_id` = o.`recurring_topic_id` "
                "SET o.`recurring_id` = t.`recurring_id`"
            ),
        )
        unique_exists = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'recurring_topic_occurrences' "
                "AND INDEX_NAME = 'uq_recurring_topic_occurrence'"
            ),
        ).scalar()
        if unique_exists:
            connection.execute(
                text(
                    "ALTER TABLE `recurring_topic_occurrences` "
                    "DROP INDEX `uq_recurring_topic_occurrence`"
                ),
            )
        index_exists = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'recurring_topic_occurrences' "
                "AND COLUMN_NAME = 'recurring_topic_id' "
                "AND INDEX_NAME <> 'PRIMARY'"
            ),
        ).scalar()
        if index_exists:
            indexes = connection.execute(
                text(
                    "SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'recurring_topic_occurrences' "
                    "AND COLUMN_NAME = 'recurring_topic_id' "
                    "AND INDEX_NAME <> 'PRIMARY'"
                ),
            ).scalars().all()
            for index_name in indexes:
                connection.execute(
                    text(f"ALTER TABLE `recurring_topic_occurrences` DROP INDEX `{index_name}`"),
                )
        connection.execute(
            text("ALTER TABLE `recurring_topic_occurrences` DROP COLUMN `recurring_topic_id`"),
        )
        connection.execute(
            text(
                "ALTER TABLE `recurring_topic_occurrences` "
                "MODIFY COLUMN `recurring_id` INT NOT NULL, "
                "ADD INDEX `ix_recurring_topic_occurrences_recurring_id` (`recurring_id`), "
                "ADD UNIQUE KEY `uq_recurring_topic_occurrence` (`recurring_id`, `occurrence_date`)"
            ),
        )

    connection.execute(text("ALTER TABLE `recurring_topics` DROP PRIMARY KEY"))
    connection.execute(text("ALTER TABLE `recurring_topics` DROP COLUMN `recurring_topic_id`"))
    connection.execute(
        text(
            "ALTER TABLE `recurring_topics` "
            "MODIFY COLUMN `recurring_id` INT NOT NULL AUTO_INCREMENT, "
            "ADD PRIMARY KEY (`recurring_id`)"
        ),
    )


def get_db():
    """Yield a request-scoped session and commit when the request succeeds."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
