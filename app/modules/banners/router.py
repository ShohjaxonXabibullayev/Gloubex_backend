from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from datetime import datetime, timezone

from app.database import get_db
from app.modules.banners.models import Banner

router = APIRouter(prefix="/banners", tags=["Banners"])

@router.get("/active")
async def get_active_banners(db: AsyncSession = Depends(get_db)):
    """Fetch active non-expired promotional banners ordered by sort_order."""
    now = datetime.now(timezone.utc)
    
    query = (
        select(Banner)
        .where(
            and_(
                Banner.is_active == True,
                or_(Banner.expires_at == None, Banner.expires_at > now)
            )
        )
        .order_by(Banner.sort_order.asc(), Banner.created_at.desc())
    )
    
    result = await db.execute(query)
    banners = result.scalars().all()
    
    # Return formatted list
    return [b.to_dict() for b in banners]
