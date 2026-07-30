from typing import Optional, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.modules.listings.models import Listing

router = APIRouter(prefix="/search", tags=["Search"])

@router.get(
    "/suggestions",
    summary="Get search suggestions and matching listings",
    description="Get real-time suggestions and matching listings as you type.",
)
async def get_search_suggestions(
    q: str = Query(..., min_length=1, max_length=100),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve search suggestions and listings matching query."""
    if not q or not q.strip():
        return {
            "suggestions": [],
            "listings": [],
        }

    # Fetch active matching listings from database
    result = await db.execute(
        select(Listing)
        .options(selectinload(Listing.images))
        .where(Listing.status == "active")
        .where(
            or_(
                Listing.title.ilike(f"%{q}%"),
                Listing.description.ilike(f"%{q}%"),
            )
        )
        .limit(5)
    )
    listings = result.scalars().all()
    
    # Extract unique title suggestions
    suggestions = list(set([l.title for l in listings]))
    
    # Format listings response
    serialized_listings = []
    for l in listings:
        cover_image = ""
        if l.images:
            cover = next((img for img in l.images if img.is_cover), l.images[0])
            cover_image = cover.thumbnail_url or cover.image_url or ""
            
        serialized_listings.append({
            "id": str(l.id),
            "title": l.title,
            "price": float(l.price) if l.price is not None else 0.0,
            "currency": l.currency,
            "thumbnail_url": cover_image,
            "region": l.region,
            "city": l.city,
        })
        
    return {
        "suggestions": suggestions,
        "listings": serialized_listings,
    }
