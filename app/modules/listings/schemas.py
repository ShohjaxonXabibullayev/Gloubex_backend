from datetime import datetime
from typing import Optional, List
import uuid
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
    children: List["CategoryResponse"] = []

    model_config = {"from_attributes": True}


class ListingCreateRequest(BaseModel):
    """Request to create a new listing."""
    category_id: int
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=20, max_length=5000)
    price: Optional[float] = Field(None, ge=0)
    currency: str = Field(default="UZS", pattern=r"^(UZS|USD|AED|EUR|RUB)$")
    is_negotiable: bool = False
    condition: str = Field(default="used", pattern=r"^(new|used|excellent)$")
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    region: Optional[str] = Field(None, max_length=100)
    city: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    market: Optional[str] = Field(None, max_length=100)
    shop_number: Optional[str] = Field(None, max_length=50)
    contact_type: str = Field(default="both", pattern=r"^(chat|phone|both)$")
    contact_phone: Optional[str] = Field(None, max_length=20)
    attributes: Optional[dict] = None
    promoted_plan_id: Optional[str] = None


class ListingUpdateRequest(BaseModel):
    """Request to update a listing."""
    category_id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=5, max_length=200)
    description: Optional[str] = Field(None, min_length=20, max_length=5000)
    price: Optional[float] = Field(None, ge=0)
    currency: Optional[str] = Field(None, pattern=r"^(UZS|USD|AED|EUR|RUB)$")
    is_negotiable: Optional[bool] = None
    condition: Optional[str] = Field(None, pattern=r"^(new|used|excellent)$")
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    region: Optional[str] = Field(None, max_length=100)
    city: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    market: Optional[str] = Field(None, max_length=100)
    shop_number: Optional[str] = Field(None, max_length=50)
    contact_type: Optional[str] = Field(None, pattern=r"^(chat|phone|both)$")
    contact_phone: Optional[str] = Field(None, max_length=20)
    attributes: Optional[dict] = None


class ListingImageResponse(BaseModel):
    """Listing image response."""
    id: uuid.UUID
    image_url: str
    thumbnail_url: str
    sort_order: int
    is_cover: bool

    model_config = {"from_attributes": True}


class ListingResponse(BaseModel):
    """Listing detail response."""
    id: uuid.UUID
    user_id: uuid.UUID
    category_id: Optional[int] = None
    title: str
    description: str
    price: Optional[float] = None
    currency: str = "UZS"
    is_negotiable: bool = False
    condition: str = "used"
    status: str = "pending"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    region: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    market: Optional[str] = None
    shop_number: Optional[str] = None
    contact_type: str = "both"
    contact_phone: Optional[str] = None
    video_url: Optional[str] = None
    views_count: int = 0
    favorites_count: int = 0
    images: List[ListingImageResponse] = []
    created_at: datetime
    updated_at: datetime
    # Seller info (joined)
    seller_name: Optional[str] = None
    seller_avatar: Optional[str] = None
    seller_rating: Optional[float] = None
    seller_phone: Optional[str] = None
    is_favorited: bool = False
    promoted_until: Optional[datetime] = None
    attributes: Optional[dict] = None

    model_config = {"from_attributes": True}


class ListingListResponse(BaseModel):
    """Listing card for list views (compact)."""
    id: uuid.UUID
    title: str
    price: Optional[float] = None
    currency: str = "UZS"
    is_negotiable: bool = False
    condition: str = "used"
    cover_image: Optional[str] = None
    region: Optional[str] = None
    city: Optional[str] = None
    views_count: int = 0
    favorites_count: int = 0
    created_at: datetime
    is_favorited: bool = False
    promoted_until: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ListingCommentCreateRequest(BaseModel):
    """Request to create a listing comment."""
    content: str = Field(..., min_length=1, max_length=1000)


class ListingCommentResponse(BaseModel):
    """Listing comment response."""
    id: uuid.UUID
    listing_id: uuid.UUID
    user_id: uuid.UUID
    content: str
    created_at: datetime
    user_name: Optional[str] = None
    user_avatar: Optional[str] = None

    model_config = {"from_attributes": True}

