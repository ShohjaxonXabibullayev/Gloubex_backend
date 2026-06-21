from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.categories.models import Category
from app.modules.categories.schemas import CategoryResponse, CategoryTreeResponse

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get(
    "",
    response_model=list[CategoryTreeResponse],
    summary="Get all categories",
    description="Get categories as a tree structure (parent → children).",
)
async def get_categories(db: AsyncSession = Depends(get_db)):
    """Get all active categories as a tree."""
    result = await db.execute(
        select(Category)
        .where(Category.is_active == True)
        .order_by(Category.sort_order, Category.id)
    )
    categories = result.scalars().all()

    # Build tree
    cat_map = {}
    roots = []

    for cat in categories:
        # Validate as CategoryResponse first to avoid triggering lazy-load of children relation
        base_data = CategoryResponse.model_validate(cat)
        # Convert to CategoryTreeResponse with an empty children list
        cat_data = CategoryTreeResponse(
            id=base_data.id,
            name_uz=base_data.name_uz,
            name_ru=base_data.name_ru,
            name_en=base_data.name_en,
            slug=base_data.slug,
            icon_url=base_data.icon_url,
            emoji=base_data.emoji,
            parent_id=base_data.parent_id,
            sort_order=base_data.sort_order,
            children=[],
        )
        cat_map[cat.id] = cat_data

    for cat in categories:
        cat_data = cat_map[cat.id]
        if cat.parent_id and cat.parent_id in cat_map:
            cat_map[cat.parent_id].children.append(cat_data)
        else:
            roots.append(cat_data)

    return roots


@router.get(
    "/{category_id}",
    response_model=CategoryResponse,
    summary="Get category",
    description="Get single category details.",
)
async def get_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get single category."""
    from app.core.exceptions import NotFoundException

    result = await db.execute(
        select(Category).where(Category.id == category_id)
    )
    category = result.scalar_one_or_none()
    if not category:
        raise NotFoundException("Category not found")

    return CategoryResponse.model_validate(category)
