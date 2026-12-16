"""HTTP schemas for session sign-in."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Email and password for session sign-in."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class EnterSessionRequest(BaseModel):
    """Target user the platform super admin wants to open in this browser."""

    user_id: str = Field(min_length=1, max_length=36)


class ChangePasswordRequest(BaseModel):
    """New password pair required after a temporary invite password."""

    password: str = Field(min_length=6, max_length=128)
    password_confirm: str = Field(min_length=6, max_length=128)


class ActivateAccountRequest(BaseModel):
    """One-time token from the self-registration welcome email."""

    token: str = Field(min_length=16, max_length=128)


class LoginResponse(BaseModel):
    """Signed-in person returned after a successful login."""

    id: str
    full_name: str
    email: str
    role_id: str
    role_key: str = ""
    permissions: list[str] = []
    is_super_admin: bool
    client_id: str | None
    is_committee_member: bool
    floor_number: str | None = None
    apartment_number: str | None = None
    license_status: str | None = None
    license_starts_at: str | None = None
    license_ends_at: str | None = None
    license_days_remaining: int | None = None
    must_change_password: bool = False
    avatar_url: str = ""
    identification_number: str = ""
    # residential | multifamily — drives branding (logo) in the admin SPA.
    client_type: str | None = None
    client_type_id: str | None = None
    # Present when a super admin is browsing as another user in this browser only.
    impersonator_id: str | None = None


class ForgotPasswordRequest(BaseModel):
    """Email used to start the password-recovery flow."""

    email: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    """One-time recovery token plus the replacement password pair."""

    token: str = Field(min_length=16, max_length=128)
    password: str = Field(min_length=6, max_length=128)
    password_confirm: str = Field(min_length=6, max_length=128)

