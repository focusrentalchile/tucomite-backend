"""Session sign-in and sign-out."""

from dataclasses import replace
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import (
    SESSION_IMPERSONATOR_KEY,
    SESSION_USER_KEY,
    Actor,
    get_current_actor,
)
from app.core.database import get_db
from app.domain.access import UserRecord
from app.domain.license import evaluate_license
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository
from app.schemas.auth import (
    ActivateAccountRequest,
    ChangePasswordRequest,
    EnterSessionRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    ResetPasswordRequest,
)
from app.services.onboarding_email import send_password_reset_email
from app.services.committee_access import ensure_committee_access, is_listed_committee_member
from app.services.multifamily_owner import migrate_user_to_multifamily_owner, resolve_session_role
from app.utils.passwords import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _login_response(
    *,
    user: UserRecord,
    role_key: str,
    permissions: list[str],
    is_super_admin: bool,
    is_committee_member: bool,
    client,
    impersonator_id: str | None = None,
) -> LoginResponse:
    license = (
        None
        if is_super_admin or client is None
        else evaluate_license(client.license_starts_at, client.license_ends_at)
    )
    client_type = None if client is None else getattr(client, "client_type", None)
    client_type_id = None if client is None else getattr(client, "client_type_id", None)
    return LoginResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role_id=user.role_id,
        role_key=role_key,
        permissions=permissions,
        is_super_admin=is_super_admin,
        client_id=user.client_id,
        is_committee_member=is_committee_member,
        floor_number=user.floor_number,
        apartment_number=user.apartment_number,
        license_status=None if license is None else license.status,
        license_starts_at=None if license is None else license.starts_at,
        license_ends_at=None if license is None else license.ends_at,
        license_days_remaining=None if license is None else license.days_remaining,
        must_change_password=bool(user.must_change_password),
        avatar_url=user.avatar_url or "",
        identification_number=user.rut or "",
        client_type=client_type,
        client_type_id=client_type_id,
        impersonator_id=impersonator_id,
    )


def _impersonator_from_request(request: Request) -> str | None:
    value = request.session.get(SESSION_IMPERSONATOR_KEY)
    return str(value) if value else None


def _bind_browser_session(
    request: Request,
    db: Session,
    access: SqlAccessRepository,
    *,
    user: UserRecord,
    role,
    client,
    impersonator_id: str | None = None,
) -> LoginResponse:
    """Point this browser cookie at ``user``. Other browsers keep their own cookies."""
    user, role = migrate_user_to_multifamily_owner(access, user, role, client=client)
    request.session.clear()
    request.session[SESSION_USER_KEY] = user.id
    if impersonator_id:
        request.session[SESSION_IMPERSONATOR_KEY] = impersonator_id
    role_key, permission_set = resolve_session_role(access, role, client=client)
    permissions = sorted(permission_set)
    if not role.system:
        ensure_committee_access(db, user.id, role.name, permission_set)
    return _login_response(
        user=user,
        role_key=role_key,
        permissions=permissions,
        is_super_admin=role.system,
        is_committee_member=is_listed_committee_member(db, user.id),
        client=client,
        impersonator_id=impersonator_id,
    )


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> LoginResponse:
    """Validate credentials and store the user id in the signed session cookie."""
    access = SqlAccessRepository(db)
    email = body.email.strip().lower()
    # Same email may exist in more than one building; pick the row whose password matches.
    candidates = access.list_users_by_email(email)
    user = next(
        (item for item in candidates if verify_password(body.password, item.password_hash)),
        None,
    )
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if user.account_closed_at:
        raise HTTPException(status_code=403, detail="account_closed")
    if user.activation_token:
        raise HTTPException(status_code=403, detail="account_inactive")
    role = access.get_role(user.role_id)
    if role is None:
        raise HTTPException(status_code=503, detail="Role is not available.")

    client = SqlClientRepository(db).get_client(user.client_id) if user.client_id else None
    if not role.system and user.client_id:
        if client is None:
            raise HTTPException(status_code=403, detail="license_inactive")
        license = evaluate_license(client.license_starts_at, client.license_ends_at)
        if license.status == "inactive":
            raise HTTPException(status_code=403, detail="license_inactive")

    return _bind_browser_session(
        request,
        db,
        access,
        user=user,
        role=role,
        client=client,
    )


@router.post("/logout", status_code=204, response_class=Response)
def logout(request: Request) -> Response:
    """Clear the session cookie."""
    request.session.clear()
    return Response(status_code=204)


@router.post("/enter-session", response_model=LoginResponse)
def enter_session(
    body: EnterSessionRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Open another user's session in this browser only (super admin support tool).

    Does not invalidate cookies on other devices, so the person stays signed in
    wherever they already are.
    """
    existing_impersonator = _impersonator_from_request(request)
    if actor.is_super_admin:
        impersonator_id = actor.user_id
    elif existing_impersonator:
        impersonator_id = existing_impersonator
    else:
        raise HTTPException(status_code=403, detail="Forbidden.")

    access = SqlAccessRepository(db)
    target = access.get_user(body.user_id)
    if target is None or target.account_closed_at:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == impersonator_id:
        raise HTTPException(status_code=400, detail="Cannot enter your own session.")
    role = access.get_role(target.role_id)
    if role is None:
        raise HTTPException(status_code=503, detail="Role is not available.")
    if role.system:
        raise HTTPException(status_code=403, detail="Cannot enter a system account.")

    client = SqlClientRepository(db).get_client(target.client_id) if target.client_id else None
    if target.client_id:
        if client is None:
            raise HTTPException(status_code=403, detail="license_inactive")
        license = evaluate_license(client.license_starts_at, client.license_ends_at)
        if license.status == "inactive":
            raise HTTPException(status_code=403, detail="license_inactive")

    return _bind_browser_session(
        request,
        db,
        access,
        user=target,
        role=role,
        client=client,
        impersonator_id=impersonator_id,
    )


@router.post("/exit-session", response_model=LoginResponse)
def exit_session(
    request: Request,
    _: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Return this browser to the super admin who opened the entered session."""
    impersonator_id = _impersonator_from_request(request)
    if not impersonator_id:
        raise HTTPException(status_code=400, detail="Not impersonating.")
    access = SqlAccessRepository(db)
    user = access.get_user(impersonator_id)
    if user is None or user.account_closed_at:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Authentication required.")
    role = access.get_role(user.role_id)
    if role is None or not role.system:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Authentication required.")
    client = SqlClientRepository(db).get_client(user.client_id) if user.client_id else None
    return _bind_browser_session(
        request,
        db,
        access,
        user=user,
        role=role,
        client=client,
    )


@router.post("/activate", response_model=LoginResponse)
def activate_account(
    body: ActivateAccountRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Activate a self-registered account from the welcome email token and open a session."""
    access = SqlAccessRepository(db)
    user = access.get_user_by_activation_token(body.token)
    if user is None:
        raise HTTPException(status_code=404, detail="invalid_activation_token")
    if user.account_closed_at:
        raise HTTPException(status_code=403, detail="account_closed")
    activated = replace(user, activation_token=None)
    access.save_user(activated)
    role = access.get_role(activated.role_id)
    if role is None:
        raise HTTPException(status_code=503, detail="Role is not available.")
    client = SqlClientRepository(db).get_client(activated.client_id) if activated.client_id else None
    if not role.system and activated.client_id:
        if client is None:
            raise HTTPException(status_code=403, detail="license_inactive")
        license = evaluate_license(client.license_starts_at, client.license_ends_at)
        if license.status == "inactive":
            raise HTTPException(status_code=403, detail="license_inactive")
    return _bind_browser_session(
        request,
        db,
        access,
        user=activated,
        role=role,
        client=client,
    )


@router.post("/change-password", response_model=LoginResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Replace a temporary password and clear the first-login change flag."""
    if body.password != body.password_confirm:
        raise HTTPException(status_code=422, detail="Passwords do not match.")
    access = SqlAccessRepository(db)
    user = access.get_user(actor.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    updated = replace(
        user,
        password_hash=hash_password(body.password),
        must_change_password=False,
    )
    access.save_user(updated)
    client = SqlClientRepository(db).get_client(updated.client_id) if updated.client_id else None
    access_role = access.get_role(updated.role_id)
    if access_role is None:
        raise HTTPException(status_code=503, detail="Role is not available.")
    updated, access_role = migrate_user_to_multifamily_owner(
        access, updated, access_role, client=client
    )
    role_key, permission_set = resolve_session_role(access, access_role, client=client)
    permissions = sorted(permission_set)
    if not actor.is_super_admin:
        ensure_committee_access(db, updated.id, access_role.name, permission_set)
    return _login_response(
        user=updated,
        role_key=role_key,
        permissions=permissions,
        is_super_admin=actor.is_super_admin,
        is_committee_member=is_listed_committee_member(db, updated.id),
        client=client,
        impersonator_id=_impersonator_from_request(request),
    )


@router.get("/session", response_model=LoginResponse)
def read_session(
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Return the signed-in person when the session cookie is valid."""
    access = SqlAccessRepository(db)
    user = access.get_user(actor.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    client = SqlClientRepository(db).get_client(user.client_id) if user.client_id else None
    if not actor.is_super_admin and user.client_id:
        if client is None:
            raise HTTPException(status_code=403, detail="license_inactive")
        license = evaluate_license(client.license_starts_at, client.license_ends_at)
        if license.status == "inactive":
            raise HTTPException(status_code=403, detail="license_inactive")
    access_role = access.get_role(user.role_id)
    if access_role is None:
        raise HTTPException(status_code=503, detail="Role is not available.")
    user, access_role = migrate_user_to_multifamily_owner(access, user, access_role, client=client)
    role_key, permission_set = resolve_session_role(access, access_role, client=client)
    permissions = sorted(permission_set)
    if not actor.is_super_admin:
        ensure_committee_access(db, user.id, access_role.name, permission_set)
    return _login_response(
        user=user,
        role_key=role_key,
        permissions=permissions,
        is_super_admin=actor.is_super_admin,
        is_committee_member=is_listed_committee_member(db, user.id),
        client=client,
        impersonator_id=_impersonator_from_request(request),
    )


PASSWORD_RESET_TTL = timedelta(hours=1)


@router.post("/forgot-password", status_code=204, response_class=Response)
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)) -> Response:
    """Send a one-time recovery link when the email matches an active account."""
    access = SqlAccessRepository(db)
    email = body.email.strip().lower()
    candidates = [
        item
        for item in access.list_users_by_email(email)
        if not item.account_closed_at and not item.activation_token
    ]
    if not candidates:
        return Response(status_code=204)

    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + PASSWORD_RESET_TTL).isoformat().replace("+00:00", "Z")
    target = candidates[0]
    for item in candidates:
        cleared = replace(item, password_reset_token=None, password_reset_expires_at=None)
        if item.id == target.id:
            cleared = replace(
                item,
                password_reset_token=token,
                password_reset_expires_at=expires_at,
            )
        access.save_user(cleared)

    result = send_password_reset_email(
        db,
        to_email=email,
        name=target.full_name,
        reset_token=token,
    )
    if not result.sent:
        raise HTTPException(status_code=503, detail=result.error or "email_send_failed")
    return Response(status_code=204)


@router.get("/reset-password/status")
def reset_password_status(token: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    """Return whether a recovery token is still usable without consuming it."""
    access = SqlAccessRepository(db)
    user = access.get_user_by_password_reset_token(token)
    if user is None or user.account_closed_at or not user.password_reset_expires_at:
        return {"valid": False}
    expires = datetime.fromisoformat(user.password_reset_expires_at.replace("Z", "+00:00"))
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        return {"valid": False}
    return {"valid": True}


@router.post("/reset-password", status_code=204, response_class=Response)
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)) -> Response:
    """Replace the password with a one-time recovery token and invalidate the token."""
    if body.password != body.password_confirm:
        raise HTTPException(status_code=422, detail="Passwords do not match.")
    access = SqlAccessRepository(db)
    user = access.get_user_by_password_reset_token(body.token)
    if user is None:
        raise HTTPException(status_code=404, detail="invalid_reset_token")
    if user.account_closed_at:
        raise HTTPException(status_code=403, detail="account_closed")
    if not user.password_reset_expires_at:
        raise HTTPException(status_code=404, detail="invalid_reset_token")
    expires = datetime.fromisoformat(user.password_reset_expires_at.replace("Z", "+00:00"))
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        access.clear_password_reset_tokens_for_email(user.email)
        raise HTTPException(status_code=410, detail="expired_reset_token")

    # Burn the one-time token before writing the new password so the link cannot be reused.
    access.clear_password_reset_tokens_for_email(user.email)
    db.flush()

    new_hash = hash_password(body.password)
    for item in access.list_users_by_email(user.email):
        if item.account_closed_at:
            continue
        access.save_user(
            replace(
                item,
                password_hash=new_hash,
                must_change_password=False,
                password_reset_token=None,
                password_reset_expires_at=None,
            ),
        )
    return Response(status_code=204)

