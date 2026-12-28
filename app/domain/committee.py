"""Committee membership records."""

from dataclasses import dataclass


MIN_COMMITTEE_SEATS = 3
VOTER_INVITE_ROLES = frozenset({"committee", "client"})


def counted_committee_seats(registered: int, pending_invites: int) -> int:
    """Seat count used for quorum: registered voters plus pending invites, never below 3."""
    return max(MIN_COMMITTEE_SEATS, max(0, registered) + max(0, pending_invites))


@dataclass(frozen=True)
class CommitteeMemberRecord:
    """One person who belongs to the building committee."""

    user_id: str
    full_name: str
    email: str
    joined: bool = True
    invitation_id: str | None = None


class UnknownCommitteeUser(Exception):
    """Raised when the chosen user does not exist."""


class DuplicateCommitteeMember(Exception):
    """Raised when the user is already on the committee."""


class CommitteeMemberNotFound(Exception):
    """Raised when removing a user who is not on the committee."""
