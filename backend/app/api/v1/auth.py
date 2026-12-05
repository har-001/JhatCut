"""Authentication, session management, password reset, and account deletion routes."""

from datetime import timedelta
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_default_workspace
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_requests
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.models.entities import (
    BrandKit,
    PasswordResetToken,
    RefreshToken,
    User,
    Workspace,
    WorkspaceMember,
)
from app.schemas.auth import (
    AuthTokenResponse,
    DeleteAccountRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    UserOut,
    WorkspaceOut,
)
from app.services.audit import record_audit_event
from app.services.storage import get_storage_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "studio"
    return f"{base[:48]}-{uuid.uuid4().hex[:6]}"


def _issue_tokens(user: User, workspace: Workspace, db: Session) -> AuthTokenResponse:
    settings = get_settings()
    access = create_access_token(user_id=user.id, email=user.email, role=user.role)
    raw_refresh = generate_opaque_token()
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_row)
    db.commit()
    db.refresh(user)
    db.refresh(workspace)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
        workspace=WorkspaceOut.model_validate(workspace),
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_requests("auth_register", max_per_minute=20))],
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="user",
        is_active=True,
        email_verified=False,
    )
    db.add(user)
    db.flush()

    ws_name = (payload.workspace_name or f"{user.full_name.split()[0]}'s Studio").strip()
    workspace = Workspace(
        name=ws_name,
        slug=_slugify(ws_name),
        owner_id=user.id,
        plan_tier="free",
        monthly_minutes_limit=30,
        storage_limit_mb=2048,
    )
    db.add(workspace)
    db.flush()

    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    db.add(
        BrandKit(
            workspace_id=workspace.id,
            name="Studio Default",
            primary_color="#6366F1",
            accent_color="#38BDF8",
            font_family="Inter",
            watermark_text=ws_name,
            is_default=True,
            caption_preset_json={
                "font_family": "Montserrat",
                "font_size": 52,
                "primary_color": "#FFFFFF",
                "highlight_color": "#38BDF8",
                "position": "bottom",
                "uppercase": False,
            },
        )
    )
    record_audit_event(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        workspace_id=workspace.id,
        ip_address=get_client_ip(request),
    )
    return _issue_tokens(user, workspace, db)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(limit_requests("auth_login", max_per_minute=30))],
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )
    workspace = get_user_default_workspace(user, db)
    record_audit_event(
        db,
        action="user.logged_in",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        workspace_id=workspace.id,
        ip_address=get_client_ip(request),
    )
    return _issue_tokens(user, workspace, db)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    token_digest = hash_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_digest).first()
    if not stored:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now = utcnow()
    if stored.revoked_at is not None:
        # Refresh-token reuse detected: revoke all tokens for this user.
        db.query(RefreshToken).filter(
            RefreshToken.user_id == stored.user_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token already used; please sign in again",
        )

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.query(User).filter(User.id == stored.user_id).first()
    if not user or not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")

    stored.revoked_at = now
    workspace = get_user_default_workspace(user, db)
    return _issue_tokens(user, workspace, db)


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utcnow()
    if payload.refresh_token:
        digest = hash_token(payload.refresh_token)
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id,
            RefreshToken.token_hash == digest,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now})
    else:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now})
    db.commit()
    return {"status": "logged_out"}


@router.post(
    "/password-reset/request",
    dependencies=[Depends(limit_requests("auth_reset", max_per_minute=10))],
)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email, User.deleted_at.is_(None)).first()
    response: dict = {
        "message": "If an account exists for that email, a password reset link has been prepared."
    }
    if user:
        raw = generate_opaque_token(24)
        row = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
        db.add(row)
        db.commit()
        if settings.ENVIRONMENT in ("development", "test"):
            response["dev_reset_token"] = raw
    return response


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    digest = hash_token(payload.token)
    row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == digest).first()
    now = utcnow()
    if not row or row.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used reset token")
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired")

    user = db.query(User).filter(User.id == row.user_id).first()
    if not user or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account unavailable")

    user.password_hash = hash_password(payload.new_password)
    row.used_at = now
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": now})
    record_audit_event(
        db,
        action="user.password_reset",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
    )
    db.commit()
    return {"status": "password_updated"}


@router.get("/me", response_model=MeResponse)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    workspace = get_user_default_workspace(user, db)
    return MeResponse(
        user=UserOut.model_validate(user),
        workspace=WorkspaceOut.model_validate(workspace),
    )


@router.delete("/me")
def delete_my_account(
    payload: DeleteAccountRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Password verification failed")

    storage = get_storage_service()
    owned_workspaces = db.query(Workspace).filter(Workspace.owner_id == user.id).all()
    for ws in owned_workspaces:
        storage.delete_workspace_prefix(ws.id)

    now = utcnow()
    user.is_active = False
    user.deleted_at = now
    user.email = f"deleted-{user.id}@redacted.local"
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).update({"revoked_at": now})
    record_audit_event(
        db,
        action="user.deleted",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"status": "account_deleted"}
