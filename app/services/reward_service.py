from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chore import Chore
from app.models.reward import Badge, PointTransaction, RewardTier


DEFAULT_TIERS = [
    {"name": "Tier 1", "min_points": 0, "badge_icon": "star-outline", "sort_order": 1},
    {"name": "Tier 2", "min_points": 100, "badge_icon": "star-half", "sort_order": 2},
    {"name": "Tier 3", "min_points": 300, "badge_icon": "star", "sort_order": 3},
    {"name": "Tier 4", "min_points": 600, "badge_icon": "trophy", "sort_order": 4},
]

DEFAULT_BADGES = [
    {"name": "Helper Badge", "description": "Complete your first family tasks", "points_cost": 50, "icon": "ribbon"},
    {"name": "Team Player", "description": "Consistently pitch in around the house", "points_cost": 120, "icon": "people"},
    {"name": "Family Champion", "description": "Lead the family leaderboard", "points_cost": 250, "icon": "trophy"},
    {"name": "Super Star", "description": "Unlock top-tier family recognition", "points_cost": 500, "icon": "sparkles"},
]


def ensure_seed_data(db: Session) -> None:
    """Idempotently seed default reward tiers and badges if empty."""
    tier_count = db.query(func.count(RewardTier.id)).scalar() or 0
    if tier_count == 0:
        for tier_data in DEFAULT_TIERS:
            db.add(RewardTier(**tier_data))
        db.commit()

    badge_count = db.query(func.count(Badge.id)).scalar() or 0
    if badge_count == 0:
        first_tier = db.query(RewardTier).order_by(RewardTier.sort_order.asc()).first()
        for badge_data in DEFAULT_BADGES:
            db.add(Badge(tier_id=first_tier.id if first_tier else None, **badge_data))
        db.commit()


def get_user_points(db: Session, space_id: int, user_id: int) -> int:
    total = (
        db.query(func.coalesce(func.sum(PointTransaction.points), 0))
        .filter(
            PointTransaction.space_id == space_id,
            PointTransaction.user_id == user_id,
        )
        .scalar()
    )
    return int(total or 0)


def get_family_points(db: Session, space_id: int) -> int:
    total = (
        db.query(func.coalesce(func.sum(PointTransaction.points), 0))
        .filter(
            PointTransaction.space_id == space_id,
            PointTransaction.points > 0,
        )
        .scalar()
    )
    return int(total or 0)


def handle_chore_toggle(db: Session, chore: Chore, new_status: str, actor_id: int) -> None:
    """Award points on chore completion and reverse them if reopened (idempotent)."""
    net_for_chore = (
        db.query(func.coalesce(func.sum(PointTransaction.points), 0))
        .filter(
            PointTransaction.chore_id == chore.id,
            PointTransaction.tx_type.in_(["chore_award", "chore_reversal"]),
        )
        .scalar()
    )
    net_points = int(net_for_chore or 0)

    if new_status == "closed" and (chore.points_reward or 0) > 0 and net_points == 0:
        did_it = any(u.id == actor_id for u in chore.assignees)
        recipient_id = actor_id if did_it else (chore.assignee_id or actor_id)
        db.add(
            PointTransaction(
                space_id=chore.space_id,
                user_id=recipient_id,
                chore_id=chore.id,
                points=int(chore.points_reward),
                tx_type="chore_award",
                description=f"Completed chore: {chore.title}",
            )
        )
        db.commit()
    elif new_status == "open" and net_points > 0:
        last_award = (
            db.query(PointTransaction)
            .filter(
                PointTransaction.chore_id == chore.id,
                PointTransaction.tx_type == "chore_award",
            )
            .order_by(PointTransaction.id.desc())
            .first()
        )
        recipient_id = last_award.user_id if last_award else (chore.assignee_id or actor_id)
        db.add(
            PointTransaction(
                space_id=chore.space_id,
                user_id=recipient_id,
                chore_id=chore.id,
                points=-net_points,
                tx_type="chore_reversal",
                description=f"Reopened chore: {chore.title}",
            )
        )
        db.commit()
