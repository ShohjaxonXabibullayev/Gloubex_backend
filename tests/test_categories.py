import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.categories.models import Category

@pytest.mark.asyncio
async def test_get_categories_empty(client: AsyncClient):
    response = await client.get("/api/v1/categories")
    assert response.status_code == 200
    assert response.json() == []

@pytest.mark.asyncio
async def test_seed_and_get_categories(client: AsyncClient, db: AsyncSession):
    from app.modules.categories.seed import CATEGORIES
    
    for cat_data in CATEGORIES:
        data = cat_data.copy()
        children = data.pop("children", [])
        parent = Category(**data)
        db.add(parent)
        await db.flush()
        
        for i, child_data in enumerate(children):
            child = Category(
                **child_data,
                parent_id=parent.id,
                emoji=data.get("emoji"),
                sort_order=i + 1,
            )
            db.add(child)
            
    await db.commit()

    # Fetch categories
    response = await client.get("/api/v1/categories")
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    
    # Check that children are populated
    electronics = next(c for c in data if c["slug"] == "electronics")
    assert len(electronics["children"]) > 0
    assert electronics["children"][0]["slug"] == "phones"

@pytest.mark.asyncio
async def test_get_single_category(client: AsyncClient, db: AsyncSession):
    cat = Category(
        name_uz="Test",
        name_ru="Тест",
        name_en="Test",
        slug="test-slug",
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)

    response = await client.get(f"/api/v1/categories/{cat.id}")
    assert response.status_code == 200
    assert response.json()["slug"] == "test-slug"
    
    # Not found
    response_nf = await client.get("/api/v1/categories/99999")
    assert response_nf.status_code == 404
