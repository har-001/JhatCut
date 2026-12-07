"""Authentication, OAuth login (Google/Facebook), session management, and account deletion routes."""

import base64
from datetime import timedelta
import hashlib
import re
import secrets
from typing import List, Optional
from urllib.parse import urlparse
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_default_workspace
from app.core.config import Settings, get_settings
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
    AuthOAuthState,
    BrandKit,
    PasswordResetToken,
    RefreshToken,
    User,
    UserIdentity,
    Workspace,
    WorkspaceMember,
)
from app.schemas.auth import (
    AuthOAuthAuthorizeRequest,
    AuthOAuthAuthorizeResponse,
    AuthOAuthCallbackRequest,
    AuthOAuthProviderOut,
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
from app.services.oauth_login import (
    AUTH_OAUTH_PROVIDERS,
    AuthOAuthConfigurationError,
    get_auth_oauth_provider,
)
from app.services.storage import get_storage_service

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_oauth_provider_factory():
    """FastAPI dependency returning a factory for auth OAuth adapters (cleanly overridable in tests)."""
    return get_auth_oauth_provider


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "studio"
    return f"{base[:48]}-{uuid.uuid4().hex[:6]}"


def _make_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _validate_oauth_redirect_uri(redirect_uri: str, settings: Settings) -> str:
    parsed = urlparse(redirect_uri.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.path.startswith("/auth/callback"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth callback redirect_uri",
        )
    origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    allowed = {o.rstrip("/") for o in settings.effective_cors_origins}
    is_local_dev = settings.ENVIRONMENT in ("development", "test") and parsed.hostname in ("localhost", "127.0.0.1")
    if origin not in allowed and not is_local_dev:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Redirect URI origin is not in allowed CORS/FRONTEND_URL origins",
        )
    return redirect_uri.strip()


def _provision_user_with_workspace(
    db: Session,
    *,
    email: str,
    full_name: str,
    password_hash: str,
    email_verified: bool,
    auth_provider: str,
    avatar_url: Optional[str],
    workspace_name: Optional[str],
    request: Request,
    audit_action: str,
) -> tuple[User, Workspace]:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=password_hash,
        role="user",
        auth_provider=auth_provider,
        avatar_url=avatar_url,
        is_active=True,
        email_verified=email_verified,
    )
    db.add(user)
    db.flush()

    first_name = (full_name.split()[0] if full_name.strip() else "Creator")
    ws_name = (workspace_name or f"{first_name}'s Studio").strip()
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
        action=audit_action,
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        workspace_id=workspace.id,
        ip_address=get_client_ip(request),
        metadata={"auth_provider": auth_provider},
    )
    return user, workspace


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

    user, workspace = _provision_user_with_workspace(
        db,
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        email_verified=False,
        auth_provider="email",
        avatar_url=None,
        workspace_name=payload.workspace_name,
        request=request,
        audit_action="user.registered",
    )
    return _issue_tokens(user, workspace, db)


@router.get("/oauth/providers", response_model=List[AuthOAuthProviderOut])
def list_auth_oauth_providers(
    provider_factory=Depends(get_auth_oauth_provider_factory),
):
    settings = get_settings()
    frontend = settings.FRONTEND_URL.rstrip("/")
    items: List[AuthOAuthProviderOut] = []
    for name in AUTH_OAUTH_PROVIDERS:
        adapter = provider_factory(name)
        callback_path = f"/auth/callback?provider={adapter.provider}"
        items.append(
            AuthOAuthProviderOut(
                provider=adapter.provider,
                display_name=adapter.display_name,
                configured=adapter.is_configured(),
                missing_env_keys=adapter.missing_env_keys(),
                callback_path=callback_path,
                backend_callback_hint=f"{frontend}{callback_path}",
                setup_url=adapter.setup_url,
                documentation_notes=adapter.documentation_notes,
            )
        )
    return items


@router.post(
    "/oauth/{provider}/authorize",
    response_model=AuthOAuthAuthorizeResponse,
    dependencies=[Depends(limit_requests("auth_oauth_authorize", max_per_minute=30))],
)
def start_auth_oauth(
    provider: str,
    payload: AuthOAuthAuthorizeRequest,
    db: Session = Depends(get_db),
    provider_factory=Depends(get_auth_oauth_provider_factory),
):
    try:
        adapter = provider_factory(provider)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    settings = get_settings()
    default_redirect = f"{settings.FRONTEND_URL.rstrip('/')}/auth/callback?provider={adapter.provider}"
    redirect_uri = _validate_oauth_redirect_uri(payload.redirect_uri or default_redirect, settings)
    state = secrets.token_urlsafe(32)
    verifier, challenge = _make_pkce_pair()

    try:
        auth_url = adapter.create_auth_url(
            state=state,
            code_challenge=challenge,
            redirect_uri=redirect_uri,
        )
    except AuthOAuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail=f"{exc}. Missing keys: {', '.join(adapter.missing_env_keys())}.",
        )

    db.add(
        AuthOAuthState(
            state_token=state,
            provider=adapter.provider,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            expires_at=utcnow() + timedelta(minutes=10),
        )
    )
    db.commit()
    return AuthOAuthAuthorizeResponse(
        provider=adapter.provider,
        state=state,
        authorization_url=auth_url,
    )


@router.post(
    "/oauth/{provider}/callback",
    response_model=AuthTokenResponse,
    dependencies=[Depends(limit_requests("auth_oauth_callback", max_per_minute=25))],
)
def complete_auth_oauth_callback(
    provider: str,
    payload: AuthOAuthCallbackRequest,
    request: Request,
    db: Session = Depends(get_db),
    provider_factory=Depends(get_auth_oauth_provider_factory),
):
    try:
        adapter = provider_factory(provider)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    state_row = (
        db.query(AuthOAuthState)
        .filter(
            AuthOAuthState.state_token == payload.state,
            AuthOAuthState.provider == adapter.provider,
        )
        .first()
    )
    now = utcnow()
    if not state_row or state_row.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already-used OAuth state")
    exp = state_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=now.tzinfo)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth login session expired; please try again")

    state_row.used_at = now
    try:
        profile = adapter.exchange_and_fetch_profile(
            code=payload.code,
            code_verifier=state_row.code_verifier,
            redirect_uri=state_row.redirect_uri,
        )
    except AuthOAuthConfigurationError as exc:
        db.commit()
        raise HTTPException(status_code=status.HTTP_412_PRECONDITION_FAILED, detail=str(exc))
    except ValueError as exc:
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"{adapter.display_name} OAuth exchange failed: {str(exc)[:220]}",
        )

    identity = (
        db.query(UserIdentity)
        .filter(
            UserIdentity.provider == adapter.provider,
            UserIdentity.provider_user_id == profile.provider_user_id,
        )
        .first()
    )
    if identity:
        user = db.query(User).filter(User.id == identity.user_id).first()
        if not user or not user.is_active or user.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
        identity.email = profile.email
        if profile.avatar_url:
            identity.avatar_url = profile.avatar_url
            if not user.avatar_url:
                user.avatar_url = profile.avatar_url
        workspace = get_user_default_workspace(user, db)
        record_audit_event(
            db,
            action="user.oauth_logged_in",
            resource_type="user",
            resource_id=user.id,
            user_id=user.id,
            workspace_id=workspace.id,
            ip_address=get_client_ip(request),
            metadata={"provider": adapter.provider},
        )
        return _issue_tokens(user, workspace, db)

    # New external identity: match verified existing email or provision brand-new user + workspace
    existing_user = db.query(User).filter(User.email == profile.email).first()
    if existing_user:
        if not existing_user.is_active or existing_user.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
        if adapter.provider == "google" and not profile.email_verified:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verify your Google email address before linking it to an existing account.",
            )
        user = existing_user
        if profile.email_verified and not user.email_verified:
            user.email_verified = True
        if profile.avatar_url and not user.avatar_url:
            user.avatar_url = profile.avatar_url
        workspace = get_user_default_workspace(user, db)
        audit_action = "user.oauth_linked"
    else:
        user, workspace = _provision_user_with_workspace(
            db,
            email=profile.email,
            full_name=profile.full_name,
            password_hash=hash_password(generate_opaque_token(48)),
            email_verified=profile.email_verified,
            auth_provider=adapter.provider,
            avatar_url=profile.avatar_url,
            workspace_name=None,
            request=request,
            audit_action="user.oauth_registered",
        )
        audit_action = "user.oauth_registered"

    db.add(
        UserIdentity(
            user_id=user.id,
            provider=adapter.provider,
            provider_user_id=profile.provider_user_id,
            email=profile.email,
            avatar_url=profile.avatar_url,
        )
    )
    if audit_action == "user.oauth_linked":
        record_audit_event(
            db,
            action=audit_action,
            resource_type="user",
            resource_id=user.id,
            user_id=user.id,
            workspace_id=workspace.id,
            ip_address=get_client_ip(request),
            metadata={"provider": adapter.provider},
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
