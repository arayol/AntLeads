"""Editable LLM classification settings endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.database import get_db
from apps.api.models import UserORM
from apps.api.services import classification as classification_service

router = APIRouter()


class ClassificationSettingsPayload(BaseModel):
    enabled: bool = True
    endpoint_url: str
    model: str
    api_key: str | None = None
    clear_api_key: bool = False
    system_prompt: str
    user_prompt_template: str
    confidence_threshold: float = 0.60


async def get_classification_user(
    request: Request, db: AsyncSession = Depends(get_db)
) -> UserORM:
    user_id = request.session.get("user_id") if request else None
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = await db.get(UserORM, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


@router.get("/settings")
async def get_settings(
    db: AsyncSession = Depends(get_db),
    _user: UserORM = Depends(get_classification_user),
):
    current = await classification_service.get_or_create_settings(db)
    await db.commit()
    return {"settings": classification_service.serialize_settings(current)}


@router.put("/settings")
async def update_settings(
    payload: ClassificationSettingsPayload,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_classification_user),
):
    try:
        current = await classification_service.update_settings(
            db, payload.model_dump(), username=user.username
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return {"settings": classification_service.serialize_settings(current)}
