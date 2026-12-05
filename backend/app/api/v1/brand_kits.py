"""Brand Kit CRUD endpoints for reusable creator styles, watermarks, and caption presets."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_user_default_workspace, verify_workspace_access
from app.core.database import get_db
from app.models.entities import BrandKit, User
from app.schemas.editor import BrandKitCreate, BrandKitOut, BrandKitUpdate

router = APIRouter(prefix="/brand-kits", tags=["brand-kits"])


@router.get("", response_model=List[BrandKitOut])
def list_brand_kits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = db.query(BrandKit).filter(BrandKit.workspace_id == ws.id).order_by(BrandKit.is_default.desc(), BrandKit.created_at.asc()).all()
    return [BrandKitOut.model_validate(k) for k in rows]


@router.post("", response_model=BrandKitOut, status_code=status.HTTP_201_CREATED)
def create_brand_kit(
    payload: BrandKitCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = get_user_default_workspace(user, db)
    if payload.is_default:
        db.query(BrandKit).filter(BrandKit.workspace_id == ws.id).update({"is_default": False})
    kit = BrandKit(
        workspace_id=ws.id,
        name=payload.name.strip(),
        primary_color=payload.primary_color,
        accent_color=payload.accent_color,
        font_family=payload.font_family,
        watermark_text=payload.watermark_text,
        watermark_position=payload.watermark_position,
        watermark_opacity=payload.watermark_opacity,
        caption_preset_json=payload.caption_preset_json,
        is_default=payload.is_default,
    )
    db.add(kit)
    db.commit()
    db.refresh(kit)
    return BrandKitOut.model_validate(kit)


@router.patch("/{kit_id}", response_model=BrandKitOut)
def update_brand_kit(
    kit_id: str,
    payload: BrandKitUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kit = db.query(BrandKit).filter(BrandKit.id == kit_id).first()
    if not kit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand kit not found")
    verify_workspace_access(kit.workspace_id, user, db)

    if payload.is_default:
        db.query(BrandKit).filter(BrandKit.workspace_id == kit.workspace_id).update({"is_default": False})
    for field in (
        "name",
        "primary_color",
        "accent_color",
        "font_family",
        "watermark_text",
        "watermark_position",
        "watermark_opacity",
        "caption_preset_json",
        "is_default",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(kit, field, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(kit)
    return BrandKitOut.model_validate(kit)


@router.delete("/{kit_id}")
def delete_brand_kit(
    kit_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kit = db.query(BrandKit).filter(BrandKit.id == kit_id).first()
    if not kit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand kit not found")
    verify_workspace_access(kit.workspace_id, user, db)
    db.delete(kit)
    db.commit()
    return {"status": "deleted", "kit_id": kit_id}
