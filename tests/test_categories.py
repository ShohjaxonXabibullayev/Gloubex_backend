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
    
    # Mirror seed_categories(): the tree is more than two levels deep, so
    # inserting has to recurse. Passing a nested `children` list straight into
    # Category(**data) would hand dicts to the ORM relationship instead.
    async def insert(data: dict, parent_id: int | None = None, emoji: str | None = None):
        item = dict(data)
        children = item.pop("children", [])
        own_emoji = item.get("emoji") or emoji
        cat = Category(
            name_uz=item["name_uz"],
            name_ru=item["name_ru"],
            name_en=item.get("name_en"),
            slug=item["slug"],
            emoji=own_emoji,
            sort_order=item.get("sort_order", 0),
            parent_id=parent_id,
        )
        db.add(cat)
        await db.flush()
        for i, child in enumerate(children):
            child_data = dict(child)
            child_data.setdefault("sort_order", i + 1)
            await insert(child_data, parent_id=cat.id, emoji=own_emoji)

    for i, cat_data in enumerate(CATEGORIES):
        top = dict(cat_data)
        top.setdefault("sort_order", i + 1)
        await insert(top)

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
