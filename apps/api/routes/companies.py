"""Read-only company endpoints for the Phase 2 grouping projection."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from apps.api.database import get_db
from apps.api.models import CompanyORM, LeadORM
from apps.api.routes.leads import orm_to_pydantic
from packages.core.schemas.lead import LeadResponse

router = APIRouter()


def _company_summary(company: CompanyORM) -> dict:
    return {
        "id": str(company.id),
        "name": company.name,
        "normalized_name": company.normalized_name,
        "created_at": company.created_at.isoformat() if company.created_at else None,
        "updated_at": company.updated_at.isoformat() if company.updated_at else None,
    }


@router.get("")
async def list_companies(db: AsyncSession = Depends(get_db)):
    """List persisted companies with contact and touch counts."""
    result = await db.execute(
        select(CompanyORM)
        .options(
            selectinload(CompanyORM.leads).selectinload(LeadORM.interactions),
        )
        .order_by(CompanyORM.name)
    )
    companies = result.scalars().all()
    return {
        "companies": [
            {
                **_company_summary(company),
                "contact_count": len(company.leads or []),
                "touch_count": sum(len(lead.interactions or []) for lead in (company.leads or [])),
            }
            for company in companies
        ]
    }


@router.get("/{company_id}")
async def get_company(company_id: UUID, db: AsyncSession = Depends(get_db)):
    """Return a company with its contacts and consolidated touch timeline."""
    result = await db.execute(
        select(CompanyORM)
        .options(
            selectinload(CompanyORM.leads).selectinload(LeadORM.interactions),
        )
        .where(CompanyORM.id == company_id)
    )
    company = result.scalar_one_or_none()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    contacts = sorted(company.leads or [], key=lambda lead: (lead.name or "").casefold())
    timeline: list[dict] = []
    for lead in contacts:
        for interaction in lead.interactions or []:
            timeline.append(
                {
                    "id": str(interaction.id),
                    "company_id": str(company.id),
                    "contact_id": str(lead.id),
                    "contact_name": lead.name,
                    "type": interaction.type,
                    "channel": interaction.type,
                    "date": interaction.date,
                    "summary": interaction.summary or "",
                    "text": interaction.text or "",
                    "created_at": (
                        interaction.created_at.isoformat() if interaction.created_at else None
                    ),
                }
            )
    timeline.sort(
        key=lambda item: (item["date"] or "", item["created_at"] or ""),
        reverse=True,
    )

    return {
        "company": _company_summary(company),
        "contacts": [
            LeadResponse(**orm_to_pydantic(lead).model_dump()).model_dump(mode="json")
            for lead in contacts
        ],
        "timeline": timeline,
    }
