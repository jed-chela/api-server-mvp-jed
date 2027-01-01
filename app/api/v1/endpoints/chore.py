from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.database.deps import get_db, get_current_user
from app.models.user import User
from app.models.family import FamilyMember
from app.models.chore import Chore
from app.schemas.chore import ChoreCreate, ChoreUpdate, ChoreResponse
from app.services.family_service import check_members
from app.services.notification_service import notify_space_members
from app.services.reward_service import handle_chore_toggle
from app.services.settings_service import (
    check_may_complete,
    check_may_set_points,
    family_settings,
    member_kind,
)

router = APIRouter(prefix="/chores", tags=["Chores"])


def get_member(db: Session, user_id: int) -> FamilyMember:
    member = db.query(FamilyMember).filter(FamilyMember.user_id == user_id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of any family space"
        )
    return member


def get_user_space_id(db: Session, user_id: int) -> int:
    return get_member(db, user_id).space_id


def set_assignees(db: Session, chore: Chore, user_ids: List[int]) -> None:
    ids = list(dict.fromkeys(user_ids))
    check_members(
        db,
        chore.space_id,
        ids,
        "Assignee is not a member of your family space",
        already=[u.id for u in chore.assignees],
    )
    chore.assignees = db.query(User).filter(User.id.in_(ids)).all() if ids else []
    chore.assignee_id = ids[0] if ids else None


@router.get("/", response_model=List[ChoreResponse])
def get_chores(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    chores = db.query(Chore).filter(Chore.space_id == space_id).all()
    return chores


@router.post("/", response_model=ChoreResponse, status_code=status.HTTP_201_CREATED)
def create_chore(
    payload: ChoreCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    member = get_member(db, current_user.id)
    space_id = member.space_id
    if payload.status == "closed":
        check_may_complete(db, member)
    if payload.points_reward:
        check_may_set_points(member)

    db_chore = Chore(
        space_id=space_id,
        title=payload.title,
        description=payload.description,
        due_date=payload.due_date,
        due_time=payload.due_time,
        status=payload.status,
        points_reward=payload.points_reward
    )
    ids = payload.assignee_ids
    if ids is None:
        ids = [payload.assignee_id] if payload.assignee_id else []
    set_assignees(db, db_chore, ids)
    db.add(db_chore)
    db.commit()
    db.refresh(db_chore)
    return db_chore


@router.put("/{id}", response_model=ChoreResponse)
def update_chore(
    id: int,
    payload: ChoreUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    db_chore = db.query(Chore).filter(Chore.id == id, Chore.space_id == space_id).first()
    if not db_chore:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chore not found"
        )

    updates = payload.model_dump(exclude_unset=True)
    if updates.get("points_reward", db_chore.points_reward) != db_chore.points_reward:
        check_may_set_points(get_member(db, current_user.id))
    if updates.get("status", db_chore.status) != db_chore.status:
        check_may_complete(db, get_member(db, current_user.id))
        db_chore.awaiting_approval = False
    assignee_id = updates.pop("assignee_id", None)
    assignee_ids = updates.pop("assignee_ids", None)
    if assignee_ids is not None:
        set_assignees(db, db_chore, assignee_ids)
    elif "assignee_id" in payload.model_fields_set:
        set_assignees(db, db_chore, [assignee_id] if assignee_id else [])
    for field, value in updates.items():
        setattr(db_chore, field, value)

    db.commit()
    db.refresh(db_chore)
    return db_chore


@router.patch("/{id}/toggle", response_model=ChoreResponse)
def toggle_chore_status(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    db_chore = db.query(Chore).filter(Chore.id == id, Chore.space_id == space_id).first()
    if not db_chore:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chore not found"
        )

    member = get_member(db, current_user.id)
    check_may_complete(db, member)
    db_chore.status = "closed" if db_chore.status == "open" else "open"
    closing = db_chore.status == "closed"
    db_chore.completed_by = current_user.id if closing else None
    db_chore.awaiting_approval = bool(
        closing
        and db_chore.points_reward
        and member_kind(member.role) != "parent"
        and family_settings(db, space_id).approve_points
    )
    db.commit()
    db.refresh(db_chore)

    if not db_chore.awaiting_approval:
        handle_chore_toggle(db, db_chore, db_chore.status, current_user.id)
    if db_chore.status == "closed":
        actor_name = f"{current_user.firstname} {current_user.surname}".strip() or current_user.email
        notify_space_members(
            db=db,
            space_id=space_id,
            actor_id=current_user.id,
            title="Chore completed",
            subtitle=f"{actor_name} completed \"{db_chore.title}\""
            + (". Approve it to award the points" if db_chore.awaiting_approval else ""),
            notification_type="chore_completed",
            reference_id=db_chore.id,
        )
    return db_chore


@router.post("/{id}/approve", response_model=ChoreResponse)
def approve_chore(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Award the points of a chore that is waiting for a parent."""
    member = get_member(db, current_user.id)
    if member_kind(member.role) != "parent":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a parent can approve this chore"
        )
    db_chore = db.query(Chore).filter(Chore.id == id, Chore.space_id == member.space_id).first()
    if not db_chore:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chore not found"
        )
    if db_chore.awaiting_approval:
        db_chore.awaiting_approval = False
        db.commit()
        db.refresh(db_chore)
        earner_id = db_chore.completed_by or db_chore.assignee_id
        if earner_id:
            handle_chore_toggle(db, db_chore, "closed", earner_id)
    return db_chore


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chore(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    db_chore = db.query(Chore).filter(Chore.id == id, Chore.space_id == space_id).first()
    if not db_chore:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chore not found"
        )

    db.delete(db_chore)
    db.commit()
    return None
