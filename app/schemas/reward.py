from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class RewardTierResponse(BaseModel):
    id: int
    name: str
    min_points: int
    badge_icon: Optional[str] = None
    sort_order: int

    class Config:
        from_attributes = True


class PointTransactionResponse(BaseModel):
    id: int
    space_id: int
    user_id: int
    chore_id: Optional[int] = None
    points: int
    tx_type: str
    description: str
    created_at: datetime

    class Config:
        from_attributes = True


class BadgeResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    points_cost: int
    tier_id: Optional[int] = None
    icon: Optional[str] = None
    claimed: bool = False

    class Config:
        from_attributes = True


class BadgeClaimRequest(BaseModel):
    badge_id: int


class BadgeClaimResponse(BaseModel):
    id: int
    badge_id: int
    points_spent: int
    claimed_at: datetime
    user_points: int


class RewardsSummaryResponse(BaseModel):
    family_points: int
    user_points: int
    current_tier: Optional[RewardTierResponse] = None
    next_tier: Optional[RewardTierResponse] = None
    points_to_next_tier: int
