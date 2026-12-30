from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.deps import get_current_user, get_db
from app.models.family import FamilyMember
from app.models.reward import Badge, BadgeClaim, PointTransaction, RewardTier
from app.models.user import User
from app.schemas.reward import (
    BadgeClaimRequest,
    BadgeClaimResponse,
    BadgeResponse,
    PointTransactionResponse,
    RewardsSummaryResponse,
    RewardTierResponse,
)
from app.services.reward_service import (
    ensure_seed_data,
    get_family_points,
    get_user_points,
)

router = APIRouter(prefix="/rewards", tags=["Rewards"])


def _get_user_space_id(db: Session, user_id: int) -> int:
    member = db.query(FamilyMember).filter(FamilyMember.user_id == user_id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of any family space",
        )
    return member.space_id


@router.get("/summary", response_model=RewardsSummaryResponse)
def get_rewards_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    ensure_seed_data(db)

    user_points = get_user_points(db, space_id, current_user.id)
    family_points = get_family_points(db, space_id)

    tiers = db.query(RewardTier).order_by(RewardTier.min_points.asc()).all()
    current_tier = None
    next_tier = None
    for tier in tiers:
        if user_points >= tier.min_points:
            current_tier = tier
        elif next_tier is None:
            next_tier = tier

    points_to_next_tier = max(0, next_tier.min_points - user_points) if next_tier else 0
    return RewardsSummaryResponse(
        family_points=family_points,
        user_points=user_points,
        current_tier=current_tier,
        next_tier=next_tier,
        points_to_next_tier=points_to_next_tier,
    )


@router.get("/activities", response_model=List[PointTransactionResponse])
def get_reward_activities(
    limit: int = Query(20, ge=1, le=100),
    before_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    query = db.query(PointTransaction).filter(PointTransaction.space_id == space_id)
    if before_id is not None:
        query = query.filter(PointTransaction.id < before_id)
    return query.order_by(PointTransaction.id.desc()).limit(limit).all()


@router.get("/tiers", response_model=List[RewardTierResponse])
def get_reward_tiers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_user_space_id(db, current_user.id)
    ensure_seed_data(db)
    return db.query(RewardTier).order_by(RewardTier.sort_order.asc()).all()


@router.get("/badges", response_model=List[BadgeResponse])
def get_badges(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    ensure_seed_data(db)

    badges = db.query(Badge).order_by(Badge.points_cost.asc()).all()
    claimed_ids = {
        c.badge_id
        for c in db.query(BadgeClaim)
        .filter(BadgeClaim.space_id == space_id, BadgeClaim.user_id == current_user.id)
        .all()
    }
    return [
        BadgeResponse(
            id=b.id,
            name=b.name,
            description=b.description,
            points_cost=b.points_cost,
            tier_id=b.tier_id,
            icon=b.icon,
            claimed=b.id in claimed_ids,
        )
        for b in badges
    ]


@router.post("/claim", response_model=BadgeClaimResponse, status_code=status.HTTP_201_CREATED)
def claim_badge(
    payload: BadgeClaimRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    ensure_seed_data(db)

    badge = db.query(Badge).filter(Badge.id == payload.badge_id).first()
    if not badge:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Badge not found",
        )

    existing_claim = (
        db.query(BadgeClaim)
        .filter(
            BadgeClaim.space_id == space_id,
            BadgeClaim.user_id == current_user.id,
            BadgeClaim.badge_id == badge.id,
        )
        .first()
    )
    if existing_claim:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Badge already claimed",
        )

    current_points = get_user_points(db, space_id, current_user.id)
    if current_points < badge.points_cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient reward points",
        )

    claim = BadgeClaim(
        space_id=space_id,
        user_id=current_user.id,
        badge_id=badge.id,
        points_spent=badge.points_cost,
    )
    db.add(claim)

    if badge.points_cost > 0:
        db.add(
            PointTransaction(
                space_id=space_id,
                user_id=current_user.id,
                points=-badge.points_cost,
                tx_type="badge_claim",
                description=f"Claimed badge: {badge.name}",
            )
        )

    db.commit()
    db.refresh(claim)

    updated_points = get_user_points(db, space_id, current_user.id)
    return BadgeClaimResponse(
        id=claim.id,
        badge_id=claim.badge_id,
        points_spent=claim.points_spent,
        claimed_at=claim.claimed_at,
        user_points=updated_points,
    )
