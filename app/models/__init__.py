"""SQLAlchemy models."""

from app.models.access import ClientModel, FunctionalityModel, ModuleModel, RoleModel, RolePermissionModel, UserModel
from app.models.agreements import AgreementModel
from app.models.blog import BlogPostModel
from app.models.building_wall import BuildingWallPostModel
from app.models.contact import ContactMessageModel
from app.models.committee import CommitteeMemberModel
from app.models.invitation_reminders import InvitationReminderModel
from app.models.invitations import InvitationModel
from app.models.topic_mention_notices import TopicMentionNoticeModel
from app.models.legal import LegalCaseAttachmentModel, LegalCaseMessageModel, LegalCaseModel, LegalCaseReadModel
from app.models.legal_settings import LegalSettingsModel
from app.models.account import AccountClosureRequestModel
from app.models.client_settings import ClientSettingsModel
from app.models.client_types import ClientTypeModel
from app.models.management import (
    ManagementAttachmentModel,
    ManagementMessageModel,
    ManagementTaskModel,
    ManagementWorkspaceImportModel,
)
from app.models.notifications import NotificationModel
from app.models.periods import PeriodModel
from app.models.periodic_minutes import PeriodicMinutesModel
from app.models.topic_due_reminders import TopicDueReminderModel
from app.models.platform_settings import PlatformSettingsModel
from app.models.projects import ProjectAttachmentModel, ProjectModel
from app.models.recurring_topics import RecurringTopicModel, RecurringTopicOccurrenceModel
from app.models.support import (
    SupportAttachmentModel,
    SupportReplyModel,
    SupportTicketModel,
    SupportTypeModel,
)
from app.models.topics import (
    PriorityModel,
    StatusModel,
    TopicAttachmentModel,
    TopicModel,
    TopicOpinionModel,
    TopicOpinionReadModel,
    TopicVoteModel,
)

__all__ = [
    "AccountClosureRequestModel",
    "AgreementModel",
    "ClientModel",
    "ClientSettingsModel",
    "ClientTypeModel",
    "ManagementAttachmentModel",
    "BlogPostModel",
    "BuildingWallPostModel",
    "ContactMessageModel",
    "CommitteeMemberModel",
    "InvitationModel",
    "InvitationReminderModel",
    "TopicMentionNoticeModel",
    "FunctionalityModel",
    "LegalCaseAttachmentModel",
    "LegalCaseMessageModel",
    "LegalCaseModel",
    "LegalCaseReadModel",
    "LegalSettingsModel",
    "ManagementMessageModel",
    "ManagementTaskModel",
    "ManagementWorkspaceImportModel",
    "ModuleModel",
    "NotificationModel",
    "PeriodModel",
    "PlatformSettingsModel",
    "PriorityModel",
    "ProjectAttachmentModel",
    "ProjectModel",
    "RecurringTopicModel",
    "RecurringTopicOccurrenceModel",
    "RoleModel",
    "RolePermissionModel",
    "StatusModel",
    "SupportAttachmentModel",
    "SupportReplyModel",
    "SupportTicketModel",
    "SupportTypeModel",
    "TopicAttachmentModel",
    "TopicModel",
    "TopicOpinionModel",
    "TopicOpinionReadModel",
    "TopicVoteModel",
    "UserModel",
]
