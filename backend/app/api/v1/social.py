"""Social account OAuth authorization, token encryption, refresh, and disconnect endpoints."""

import base64
from datetime import timedelta
import hashlib
import secrets
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_client_ip,
    get_current_user,
    get_user_default_workspace,
    verify_workspace_access,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decrypt_secret, encrypt_secret, utcnow
from app.models.entities import OAuthState, SocialConnection, User
from app.schemas.social import (
    OAuthAuthorizeRequest,
    OAuthAuthorizeResponse,
    OAuthCallbackRequest,
    SocialConnectionOut,
    SocialPlatformInfo,
)
from app.services.audit import record_audit_event
from app.services.social.adapters import ADAPTER_CLASSES, get_social_adapter
from app.services.social.base import PlatformConfigurationError

router = APIRouter(prefix="/social", tags=["social"])


def get_adapter_dependency(platform: str):
    """Indirection point allowing clean test injection of mock HTTP transports."""
    return get_social_adapter(platform)


def _make_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


@router.get("/platforms", response_model=List[SocialPlatformInfo])
def list_platforms():
    result: List[SocialPlatformInfo] = []
    for name in ADAPTER_CLASSES:
        adapter = get_adapter_dependency(name)
        result.append(
            SocialPlatformInfo(
                platform=adapter.platform,
                display_name=adapter.display_name,
                configured=adapter.is_configured(),
                required_scopes=adapter.required_scopes,
                supports_scheduling=adapter.supports_scheduling,
                supports_direct_publish=adapter.supports_direct_publish,
                missing_env_keys=adapter.missing_env_keys,
                documentation_notes=adapter.documentation_notes,
            )
        )
    return result


@router.get("/connections", response_model=List[SocialConnectionOut])
def list_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = (
        db.query(SocialConnection)
        .filter(SocialConnection.workspace_id == ws.id)
        .order_by(SocialConnection.created_at.desc())
        .all()
    )
    return [SocialConnectionOut.model_validate(c) for c in rows]


@router.post("/oauth/{platform}/authorize", response_model=OAuthAuthorizeResponse)
def start_oauth(
    platform: str,
    payload: OAuthAuthorizeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        adapter = get_adapter_dependency(platform)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    ws = get_user_default_workspace(user, db)
    settings = get_settings()
    redirect_uri = payload.redirect_uri or f"{settings.FRONTEND_URL}/social/callback?platform={adapter.platform}"
    state = secrets.token_urlsafe(32)
    verifier, challenge = _make_pkce_pair()

    try:
        auth_url = adapter.create_auth_url(state=state, code_challenge=challenge, redirect_uri=redirect_uri)
    except PlatformConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail=f"{exc}. Required environment variables: {', '.join(adapter.missing_env_keys)}.",
        )

    db.add(
        OAuthState(
            state_token=state,
            workspace_id=ws.id,
            user_id=user.id,
            platform=adapter.platform,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            expires_at=utcnow() + timedelta(minutes=10),
        )
    )
    db.commit()
    return OAuthAuthorizeResponse(platform=adapter.platform, state=state, authorization_url=auth_url)


@router.post("/oauth/{platform}/callback", response_model=SocialConnectionOut)
def complete_oauth_callback(
    platform: str,
    payload: OAuthCallbackRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        adapter = get_adapter_dependency(platform)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    state_row = (
        db.query(OAuthState)
        .filter(OAuthState.state_token == payload.state, OAuthState.platform == adapter.platform)
        .first()
    )
    now = utcnow()
    if not state_row or state_row.used_at is not None or state_row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already-used OAuth state")
    exp = state_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=now.tzinfo)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state expired")

    state_row.used_at = now
    try:
        tokens = adapter.exchange_code(
            code=payload.code,
            code_verifier=state_row.code_verifier,
            redirect_uri=state_row.redirect_uri,
        )
        identity = adapter.get_account_identity(tokens.access_token)
    except Exception as exc:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OAuth token exchange failed: {str(exc)[:240]}",
        )

    expires_at = (
        now + timedelta(seconds=tokens.expires_in_sec)
        if tokens.expires_in_sec
        else None
    )

    existing = (
        db.query(SocialConnection)
        .filter(
            SocialConnection.workspace_id == state_row.workspace_id,
            SocialConnection.platform == adapter.platform,
            SocialConnection.account_id == identity.account_id,
        )
        .first()
    )
    if existing:
        existing.account_handle = identity.account_handle
        existing.account_name = identity.account_name
        existing.scopes = tokens.scopes or adapter.required_scopes
        existing.encrypted_access_token = encrypt_secret(tokens.access_token)
        if tokens.refresh_token:
            existing.encrypted_refresh_token = encrypt_secret(tokens.refresh_token)
        existing.token_expires_at = expires_at
        existing.status = "connected"
        existing.metadata_json = identity.metadata
        conn = existing
    else:
        conn = SocialConnection(
            workspace_id=state_row.workspace_id,
            owner_id=user.id,
            platform=adapter.platform,
            account_id=identity.account_id,
            account_handle=identity.account_handle,
            account_name=identity.account_name,
            scopes=tokens.scopes or adapter.required_scopes,
            encrypted_access_token=encrypt_secret(tokens.access_token),
            encrypted_refresh_token=encrypt_secret(tokens.refresh_token) if tokens.refresh_token else "",
            token_expires_at=expires_at,
            status="connected",
            metadata_json=identity.metadata,
        )
        db.add(conn)
        db.flush()

    record_audit_event(
        db,
        action="social.connected",
        resource_type="social_connection",
        resource_id=conn.id,
        user_id=user.id,
        workspace_id=state_row.workspace_id,
        ip_address=get_client_ip(request),
        metadata={"platform": adapter.platform, "account_id": identity.account_id},
    )
    db.commit()
    db.refresh(conn)
    return SocialConnectionOut.model_validate(conn)


@router.post("/connections/{connection_id}/refresh", response_model=SocialConnectionOut)
def refresh_social_connection(
    connection_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(SocialConnection).filter(SocialConnection.id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    verify_workspace_access(conn.workspace_id, user, db)
    if not conn.encrypted_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No refresh token stored for this account; re-authorize via OAuth.",
        )

    adapter = get_adapter_dependency(conn.platform)
    try:
        tokens = adapter.refresh_access_token(decrypt_secret(conn.encrypted_refresh_token))
    except Exception as exc:
        conn.status = "expired"
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Token refresh failed: {exc}")

    conn.encrypted_access_token = encrypt_secret(tokens.access_token)
    if tokens.refresh_token:
        conn.encrypted_refresh_token = encrypt_secret(tokens.refresh_token)
    if tokens.expires_in_sec:
        conn.token_expires_at = utcnow() + timedelta(seconds=tokens.expires_in_sec)
    conn.status = "connected"
    db.commit()
    db.refresh(conn)
    return SocialConnectionOut.model_validate(conn)


@router.delete("/connections/{connection_id}")
def disconnect_social_account(
    connection_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(SocialConnection).filter(SocialConnection.id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    verify_workspace_access(conn.workspace_id, user, db)

    adapter = get_adapter_dependency(conn.platform)
    try:
        raw_access = decrypt_secret(conn.encrypted_access_token)
        adapter.revoke_token(raw_access)
    except Exception:
        pass

    record_audit_event(
        db,
        action="social.disconnected",
        resource_type="social_connection",
        resource_id=conn.id,
        user_id=user.id,
        workspace_id=conn.workspace_id,
        ip_address=get_client_ip(request),
        metadata={"platform": conn.platform},
    )
    db.delete(conn)
    db.commit()
    return {"status": "disconnected", "connection_id": connection_id}
