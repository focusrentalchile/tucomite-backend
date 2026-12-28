"""Persistence for committee members."""

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.committee import CommitteeMemberRecord
from app.models.access import RoleModel, UserModel
from app.models.committee import CommitteeMemberModel

# Roles that sit as topic voting / confirmation seats.
VOTER_ROLE_NAMES = frozenset({"committee", "client"})


class CommitteeRepository(Protocol):
    """Persistence port used by the committee service."""

    def list_members(self) -> list[CommitteeMemberRecord]:
        """Return every committee member ordered by name."""

    def count_voter_seats(self, client_id: str | None = None) -> int:
        """Return how many users have committee or client roles in one building."""

    def list_voter_recipients(self, client_id: str) -> list[CommitteeMemberRecord]:
        """Return active client and committee users for one building (email recipients)."""

    def list_voter_user_ids(self, client_id: str) -> list[str]:
        """Return ids of active client and committee users for one building."""

    def get_member(self, user_id: str) -> CommitteeMemberRecord | None:
        """Return one committee member when present."""

    def add_member(self, user_id: str) -> None:
        """Insert one committee membership."""

    def remove_member(self, user_id: str) -> None:
        """Delete one committee membership."""

    def get_user_profile(self, user_id: str) -> CommitteeMemberRecord | None:
        """Return name and email for a user id."""


class SqlCommitteeRepository:
    """SQLAlchemy adapter for the committee_members table."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_members(self) -> list[CommitteeMemberRecord]:
        rows = self._session.execute(
            select(UserModel)
            .join(CommitteeMemberModel, CommitteeMemberModel.user_id == UserModel.id)
            .order_by(UserModel.full_name),
        ).scalars().all()
        return [self._member(row) for row in rows]

    def count_voter_seats(self, client_id: str | None = None) -> int:
        """Count registered voters plus pending committee/client invites, at least 3."""
        from app.domain.committee import VOTER_INVITE_ROLES, counted_committee_seats
        from app.models.invitations import InvitationModel

        stmt = (
            select(UserModel.id, UserModel.email)
            .join(RoleModel, RoleModel.id == UserModel.role_id)
            .where(RoleModel.name.in_(tuple(VOTER_ROLE_NAMES)))
            .where(UserModel.account_closed_at.is_(None))
        )
        if client_id:
            stmt = stmt.where(UserModel.client_id == client_id)
        registered_rows = self._session.execute(stmt).all()
        registered_emails = {(row[1] or "").strip().casefold() for row in registered_rows}
        pending = 0
        if client_id:
            invites = self._session.scalars(
                select(InvitationModel).where(
                    InvitationModel.client_id == client_id,
                    InvitationModel.kind == "building",
                    InvitationModel.registered_at.is_(None),
                ),
            ).all()
            seen: set[str] = set()
            for invite in invites:
                if (invite.role_key or "").casefold() not in VOTER_INVITE_ROLES:
                    continue
                email = (invite.email or "").strip().casefold()
                if not email or email in registered_emails or email in seen:
                    continue
                seen.add(email)
                pending += 1
            return counted_committee_seats(len(registered_rows), pending)
        return len(registered_rows)

    def list_pending_voter_invites(self, client_id: str) -> list[CommitteeMemberRecord]:
        """Pending committee/client invitations that still count as gray seats."""
        from app.domain.committee import VOTER_INVITE_ROLES
        from app.models.invitations import InvitationModel

        registered = {
            (member.email or "").strip().casefold()
            for member in self.list_voter_recipients(client_id)
        }
        # list_voter_recipients skips blank emails; also treat any active voter email as joined.
        voter_emails = {
            (row[0] or "").strip().casefold()
            for row in self._session.execute(
                select(UserModel.email)
                .join(RoleModel, RoleModel.id == UserModel.role_id)
                .where(RoleModel.name.in_(tuple(VOTER_ROLE_NAMES)))
                .where(UserModel.client_id == client_id)
                .where(UserModel.account_closed_at.is_(None)),
            ).all()
        }
        registered |= voter_emails
        pending: list[CommitteeMemberRecord] = []
        seen: set[str] = set()
        invites = self._session.scalars(
            select(InvitationModel)
            .where(
                InvitationModel.client_id == client_id,
                InvitationModel.kind == "building",
                InvitationModel.registered_at.is_(None),
            )
            .order_by(InvitationModel.name),
        ).all()
        for invite in invites:
            if (invite.role_key or "").casefold() not in VOTER_INVITE_ROLES:
                continue
            email = (invite.email or "").strip().casefold()
            if not email or email in registered or email in seen:
                continue
            seen.add(email)
            pending.append(
                CommitteeMemberRecord(
                    user_id=f"invite:{invite.id}",
                    full_name=invite.name,
                    email=invite.email,
                    joined=False,
                    invitation_id=invite.id,
                ),
            )
        return pending

    def list_voter_recipients(self, client_id: str) -> list[CommitteeMemberRecord]:
        """Return active client and committee users for topic email notifications."""
        rows = self._session.execute(
            select(UserModel)
            .join(RoleModel, RoleModel.id == UserModel.role_id)
            .where(RoleModel.name.in_(tuple(VOTER_ROLE_NAMES)))
            .where(UserModel.client_id == client_id)
            .where(UserModel.account_closed_at.is_(None))
            .order_by(UserModel.full_name),
        ).scalars().all()
        return [self._member(row) for row in rows if (row.email or "").strip()]

    def list_voter_user_ids(self, client_id: str) -> list[str]:
        """Return ids of active client and committee users in one building (in-app notices)."""
        rows = self._session.execute(
            select(UserModel.id)
            .join(RoleModel, RoleModel.id == UserModel.role_id)
            .where(RoleModel.name.in_(tuple(VOTER_ROLE_NAMES)))
            .where(UserModel.client_id == client_id)
            .where(UserModel.account_closed_at.is_(None)),
        ).all()
        return [row[0] for row in rows]

    def get_member(self, user_id: str) -> CommitteeMemberRecord | None:
        row = self._session.get(CommitteeMemberModel, user_id)
        if row is None:
            return None
        return self.get_user_profile(user_id)

    def add_member(self, user_id: str) -> None:
        self._session.add(CommitteeMemberModel(user_id=user_id))

    def remove_member(self, user_id: str) -> None:
        row = self._session.get(CommitteeMemberModel, user_id)
        if row is not None:
            self._session.delete(row)

    def get_user_profile(self, user_id: str) -> CommitteeMemberRecord | None:
        row = self._session.get(UserModel, user_id)
        if row is None:
            return None
        return self._member(row)

    def _member(self, row: UserModel) -> CommitteeMemberRecord:
        return CommitteeMemberRecord(user_id=row.id, full_name=row.full_name, email=row.email)
