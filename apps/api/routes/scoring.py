"""Configurable lead scoring settings, preview and audit endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.database import get_db
from apps.api.models import LeadORM, UserORM
from apps.api.services import scoring as scoring_service

router = APIRouter()


class ScoringConfigPayload(BaseModel):
    config: dict
    change_summary: str | None = None
    apply: bool = False


class ScoringPreviewPayload(BaseModel):
    config: dict


class UnknownSectorClassifyPayload(BaseModel):
    sector: str
    segment_name: str | None = None
    level: str | None = None
    custom_score: int | None = None
    apply: bool = False


class ManualScorePayload(BaseModel):
    score: int
    reason: str


async def get_scoring_user(request: Request, db: AsyncSession = Depends(get_db)) -> UserORM:
    user_id = request.session.get("user_id") if request else None
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = await db.get(UserORM, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


@router.get("/config")
async def get_scoring_config(
    db: AsyncSession = Depends(get_db),
    _user: UserORM = Depends(get_scoring_user),
):
    current = await scoring_service.get_latest_scoring_config(db)
    await db.commit()
    return {"config": scoring_service.serialize_config_version(current)}


@router.post("/preview")
async def preview_scoring_config(
    payload: ScoringPreviewPayload,
    db: AsyncSession = Depends(get_db),
    _user: UserORM = Depends(get_scoring_user),
):
    try:
        return await scoring_service.preview_scoring_config(db, payload.config)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/config")
async def update_scoring_config(
    payload: ScoringConfigPayload,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    try:
        result = await scoring_service.create_scoring_config_version(
            db,
            payload.config,
            username=user.username,
            change_summary=payload.change_summary,
            apply=payload.apply,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return result


@router.get("/history")
async def get_scoring_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _user: UserORM = Depends(get_scoring_user),
):
    versions = await scoring_service.list_config_versions(db, limit=limit)
    return {
        "versions": [scoring_service.serialize_config_version(version) for version in versions]
    }


@router.post("/history/{version}/restore")
async def restore_scoring_history(
    version: int,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    try:
        result = await scoring_service.restore_scoring_config_version(
            db, version, username=user.username
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return result


@router.get("/unknown-sectors")
async def get_unknown_sectors(
    db: AsyncSession = Depends(get_db),
    _user: UserORM = Depends(get_scoring_user),
):
    current = await scoring_service.get_latest_scoring_config(db)
    await db.commit()
    config = scoring_service.validate_scoring_config(current.config)
    return await scoring_service.unknown_sectors_summary(db, config)


@router.post("/unknown-sectors/classify")
async def classify_unknown_sector(
    payload: UnknownSectorClassifyPayload,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    try:
        result = await scoring_service.classify_unknown_sector(
            db,
            sector=payload.sector,
            segment_name=payload.segment_name,
            level=payload.level,
            custom_score=payload.custom_score,
            username=user.username,
            apply=payload.apply,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return result


@router.post("/recalculate")
async def recalculate_base_scores(
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    result = await scoring_service.apply_current_config_to_base(
        db, username=user.username
    )
    await db.commit()
    return result


@router.post("/leads/{lead_id}/adjust")
async def adjust_lead_score(
    lead_id: UUID,
    payload: ManualScorePayload,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    lead = await db.get(LeadORM, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    try:
        result = await scoring_service.set_manual_score(
            db,
            lead,
            score=payload.score,
            reason=payload.reason,
            username=user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return result


@router.delete("/leads/{lead_id}/adjust")
async def clear_lead_score_adjustment(
    lead_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: UserORM = Depends(get_scoring_user),
):
    lead = await db.get(LeadORM, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    result = await scoring_service.clear_manual_score(db, lead, username=user.username)
    await db.commit()
    return result
