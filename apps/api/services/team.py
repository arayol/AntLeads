"""Team responsible helpers."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models import LeadORM, UserORM


async def get_team_responsibles(db: AsyncSession) -> list[str]:
    """Return active usernames plus owners already present on leads."""
    result = await db.execute(select(UserORM.username).where(UserORM.is_active == True))  # noqa: E712
    names = {str(name).strip() for name in result.scalars().all() if name and str(name).strip()}
    result = await db.execute(select(LeadORM.owner).where(LeadORM.owner.isnot(None)))
    for owner in result.scalars().all():
        if owner and str(owner).strip():
            names.add(str(owner).strip())
    return sorted(names)
