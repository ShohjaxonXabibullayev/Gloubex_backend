from typing import Optional, List
from pydantic import BaseModel, Field


class CategoryResponse(BaseModel):
    """Category response schema."""
    id: int
    name_uz: str
    name_ru: str
    name_en: Optional[str] = None
    slug: str
    icon_url: Optional[str] = None
    emoji: Optional[str] = None
    parent_id: Optional[int] = None
    sort_order: int = 0

    model_config = {"from_attributes": True}


class CategoryTreeResponse(CategoryResponse):
    """Category with children for tree structure."""
    children: List["CategoryTreeResponse"] = []

    model_config = {"from_attributes": True}
