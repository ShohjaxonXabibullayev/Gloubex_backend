from typing import Optional
from pydantic import BaseModel, Field
from app.modules.auth.schemas import UserResponse, UserUpdateRequest

class DeviceRegisterRequest(BaseModel):
    fcm_token: str = Field(..., description="Firebase Cloud Messaging device token")
    device_type: str = Field(..., description="Device OS type (ios or android)")
    device_info: Optional[str] = Field(None, description="Optional extra info about device model/OS version")

__all__ = ["UserResponse", "UserUpdateRequest", "DeviceRegisterRequest"]
