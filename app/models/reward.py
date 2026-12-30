from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey

from app.database.base import Base


class PointTransaction(Base):
    """Ledger entry for reward points earned, reversed, or spent."""

    __tablename__ = "point_transactions"

    id = Column(Integer, primary_key=True, index=True)
    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    chore_id = Column(Integer, ForeignKey("chores.id", ondelete="SET NULL"), index=True, nullable=True)
    points = Column(Integer, nullable=False)
    tx_type = Column(String, nullable=False)  # chore_award | chore_reversal | badge_claim
    description = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class RewardTier(Base):
    """Milestone tier definition for accumulated reward points."""

    __tablename__ = "reward_tiers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    min_points = Column(Integer, nullable=False)
    badge_icon = Column(String, nullable=True)
    sort_order = Column(Integer, nullable=False, default=1)


class Badge(Base):
    """Claimable badge or perk definition."""

    __tablename__ = "badges"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    points_cost = Column(Integer, nullable=False, default=0)
    tier_id = Column(Integer, ForeignKey("reward_tiers.id", ondelete="SET NULL"), nullable=True)
    icon = Column(String, nullable=True)


class BadgeClaim(Base):
    """Record of a user claiming a badge or perk."""

    __tablename__ = "badge_claims"

    id = Column(Integer, primary_key=True, index=True)
    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    badge_id = Column(Integer, ForeignKey("badges.id", ondelete="CASCADE"), index=True, nullable=False)
    points_spent = Column(Integer, nullable=False, default=0)
    claimed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
