from typing import Optional
from pydantic import BaseModel, Field
from app.modules.auth.schemas import UserResponse, UserUpdateRequest

class DeviceRegisterRequest(BaseModel):
    fcm_token: str = Field(..., description="Firebase Cloud Messaging device token")
    device_type: str = Field(..., description="Device OS type (ios or android)")
    device_info: Optional[str] = Field(None, description="Optional extra info about device model/OS version")

class RateSellerRequest(BaseModel):
    rating: float = Field(..., ge=1.0, le=5.0)
    feedback: Optional[str] = None

class UserReportRequest(BaseModel):
    reason: str
    details: Optional[str] = None

__all__ = ["UserResponse", "UserUpdateRequest", "DeviceRegisterRequest", "RateSellerRequest", "UserReportRequest"]

