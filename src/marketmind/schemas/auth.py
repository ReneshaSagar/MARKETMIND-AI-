"""
Authentication and User Pydantic Schemas
"""

from typing import Optional, List
from pydantic import BaseModel, EmailStr


class UserRegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class UserLoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str


class UserProfileResponse(BaseModel):
    id: str
    username: str
    email: str
    role: str
    is_active: bool
    can_execute_paper_trades: bool = True
    can_approve_live_trades: bool = False
    can_modify_risk_limits: bool = False
