import secrets
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from typing import List, Optional

from app.database.deps import get_db, get_current_user
from app.models.user import User
from app.models.family import FamilySpace, FamilyMember
from app.models.invite import FamilyInvite
from app.models.invite_link import FamilyInviteLink
from app.models.settings import FamilySettings
from app.schemas.family import (
    FamilyMemberDetailResponse,
    FamilyMemberResponse,
    FamilyMemberUpdate,
    FamilySpaceResponse,
    FamilySpaceUpdate,
)
from app.schemas.invite import InviteCreate, InviteResponse, JoinRequest
from app.schemas.invite_link import (
    InviteLinkCreate,
    InviteLinkInspectResponse,
    InviteLinkResponse,
)
from app.schemas.settings import FamilySettingsData, FamilySettingsResponse
from app.services.family_service import announce_member, join_space, leave_group_chats
from app.services.settings_service import family_settings, visible_members

router = APIRouter(prefix="/family", tags=["Family"])

# No look-alike characters (0/o, 1/l/i). 10 of these 31 is about 8 x 10^14 codes,
# too many to guess while a link is valid.
INVITE_CODE_CHARS = "23456789abcdefghjkmnpqrstuvwxyz"
INVITE_CODE_LENGTH = 10


def _space_for(db: Session, viewer: FamilyMember) -> dict:
    space = viewer.space
    return dict(
        id=space.id,
        name=space.name,
        family_size=space.family_size,
        priorities=space.priorities,
        created_at=space.created_at,
        members=visible_members(db, viewer, space.members),
    )


@router.get("/settings", response_model=FamilySettingsResponse)
def get_family_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not part of any family space"
        )
    chosen = family_settings(db, member.space_id)
    return FamilySettingsResponse(**chosen.model_dump(), can_edit=member.role == "manager")


@router.put("/settings", response_model=FamilySettingsResponse)
def update_family_settings(
    payload: FamilySettingsData,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Fields left out keep their value."""
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member or member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only family space managers can change these settings"
        )
    chosen = family_settings(db, member.space_id).model_copy(
        update=payload.model_dump(exclude_unset=True)
    )
    db.merge(FamilySettings(space_id=member.space_id, **chosen.model_dump()))
    db.commit()
    return FamilySettingsResponse(**chosen.model_dump(), can_edit=True)


@router.get("/space", response_model=FamilySpaceResponse)
def get_family_space(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not part of any family space"
        )
    return _space_for(db, member)


@router.put("/space", response_model=FamilySpaceResponse)
def rename_family_space(
    payload: FamilySpaceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member or member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only family space managers can change the name"
        )
    name = payload.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The family space needs a name"
        )
    member.space.name = name
    db.commit()
    return _space_for(db, member)


@router.get("/members", response_model=List[FamilyMemberResponse])
def get_family_members(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not part of any family space"
        )

    members = db.query(FamilyMember).filter(FamilyMember.space_id == member.space_id).all()
    return visible_members(db, member, members)


# -------------------------
# INVITATION FLOWS
# -------------------------

@router.post("/invite", response_model=InviteResponse, status_code=status.HTTP_201_CREATED)
def invite_member(
    payload: InviteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Check if sender belongs to a space and is a manager
    member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of any family space"
        )

    if member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only family space managers can invite members"
        )

    # Check if target is already in this space
    if payload.type == "username":
        target_user = db.query(User).filter(User.username == payload.value).first()
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User with this username not found"
            )
        existing = db.query(FamilyMember).filter(
            FamilyMember.user_id == target_user.id,
            FamilyMember.space_id == member.space_id
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member of this family space"
            )
    elif payload.type == "email":
        target_user = db.query(User).filter(func.lower(User.email) == payload.value.strip().lower()).first()
        if target_user:
            existing = db.query(FamilyMember).filter(
                FamilyMember.user_id == target_user.id,
                FamilyMember.space_id == member.space_id
            ).first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="User is already a member of this family space"
                )

    # Inviting the same person again replaces the earlier invitation
    db.query(FamilyInvite).filter(
        FamilyInvite.space_id == member.space_id,
        FamilyInvite.invite_type == payload.type,
        func.lower(FamilyInvite.invite_value) == payload.value.strip().lower(),
        FamilyInvite.status == "pending"
    ).update({FamilyInvite.status: "cancelled"}, synchronize_session=False)

    invite = FamilyInvite(
        space_id=member.space_id,
        invite_type=payload.type,
        invite_value=payload.value.strip(),
        role=payload.role,
        display_name=payload.display_name,
        birthdate=payload.birthdate,
        status="pending",
        invited_by=current_user.id
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return invite


@router.get("/invites", response_model=List[InviteResponse])
def get_my_invites(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Fetch pending invites matching current user's email or username
    conditions = [
        (FamilyInvite.invite_type == "email") & (func.lower(FamilyInvite.invite_value) == current_user.email.lower())
    ]
    if current_user.username:
        conditions.append(
            (FamilyInvite.invite_type == "username") & (FamilyInvite.invite_value == current_user.username)
        )

    invites = db.query(FamilyInvite).filter(
        FamilyInvite.status == "pending",
        or_(*conditions)
    ).all()
    return invites


@router.post("/invites/{invite_id}/accept", response_model=FamilyMemberResponse)
def accept_invite(
    invite_id: int,
    payload: Optional[JoinRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    invite = db.query(FamilyInvite).filter(
        FamilyInvite.id == invite_id,
        FamilyInvite.status == "pending"
    ).first()

    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending invitation not found"
        )

    # Verify if invite belongs to current user
    matches = False
    if invite.invite_type == "email" and invite.invite_value.lower() == current_user.email.lower():
        matches = True
    elif invite.invite_type == "username" and current_user.username and invite.invite_value == current_user.username:
        matches = True

    if not matches:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to accept this invitation"
        )

    # Check if they are already in the space
    existing = db.query(FamilyMember).filter(
        FamilyMember.user_id == current_user.id,
        FamilyMember.space_id == invite.space_id
    ).first()

    if existing:
        invite.status = "accepted"
        db.commit()
        return existing

    new_member = join_space(
        db,
        current_user,
        invite.space_id,
        invite.role,
        leave_current=bool(payload and payload.leave_current),
        display_name=invite.display_name,
        birthdate=invite.birthdate,
    )
    invite.status = "accepted"
    db.commit()
    db.refresh(new_member)
    announce_member(db, new_member, current_user, "joined the family space")
    return new_member


@router.post("/invites/{invite_id}/decline")
def decline_invite(
    invite_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    invite = db.query(FamilyInvite).filter(
        FamilyInvite.id == invite_id,
        FamilyInvite.status == "pending"
    ).first()

    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending invitation not found"
        )

    # Verify if invite belongs to current user
    matches = False
    if invite.invite_type == "email" and invite.invite_value.lower() == current_user.email.lower():
        matches = True
    elif invite.invite_type == "username" and current_user.username and invite.invite_value == current_user.username:
        matches = True

    if not matches:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to decline this invitation"
        )

    invite.status = "declined"
    db.commit()
    return {"message": "Invitation declined"}


# -------------------------
# MEMBER ROLE MANAGEMENT
# -------------------------

def _keep_a_manager(db: Session, member: FamilyMember) -> None:
    if member.role != "manager":
        return
    other = db.query(FamilyMember.id).filter(
        FamilyMember.space_id == member.space_id,
        FamilyMember.role == "manager",
        FamilyMember.id != member.id,
    ).first()
    if not other:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot demote the last manager in the family space"
        )


@router.put("/members/{member_id}/role", response_model=FamilyMemberResponse)
def update_member_role(
    member_id: int,
    role: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Verify the current user is a manager in the space
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can modify member roles"
        )

    # Get target member
    target_member = db.query(FamilyMember).filter(
        FamilyMember.id == member_id,
        FamilyMember.space_id == current_member.space_id
    ).first()

    if not target_member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in your family space"
        )

    if role != "manager":
        _keep_a_manager(db, target_member)
    target_member.role = role
    db.commit()
    db.refresh(target_member)
    return target_member


@router.put("/members/{member_id}", response_model=FamilyMemberDetailResponse)
def update_member(
    member_id: int,
    payload: FamilyMemberUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can update member profiles"
        )

    target_member = db.query(FamilyMember).filter(
        FamilyMember.id == member_id,
        FamilyMember.space_id == current_member.space_id
    ).first()
    if not target_member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in your family space"
        )

    updates = payload.model_dump(exclude_unset=True)
    if "role" in updates and updates["role"] != "manager":
        _keep_a_manager(db, target_member)

    for field, value in updates.items():
        setattr(target_member, field, value)

    db.commit()
    db.refresh(target_member)
    return target_member


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(
    member_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can remove members"
        )

    target_member = db.query(FamilyMember).filter(
        FamilyMember.id == member_id,
        FamilyMember.space_id == current_member.space_id
    ).first()
    if not target_member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in your family space"
        )

    if target_member.user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Managers cannot remove themselves"
        )

    if target_member.role == "manager":
        other_managers = (
            db.query(FamilyMember)
            .filter(
                FamilyMember.space_id == current_member.space_id,
                FamilyMember.role == "manager",
                FamilyMember.id != target_member.id,
            )
            .count()
        )
        if other_managers == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the last manager in the family space"
            )

    leave_group_chats(db, target_member)
    db.delete(target_member)
    db.commit()
    return None


# -------------------------
# SHAREABLE INVITE LINKS
# -------------------------

@router.post("/invites/link", response_model=InviteLinkResponse, status_code=status.HTTP_201_CREATED)
def create_invite_link(
    payload: InviteLinkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can create invite links"
        )

    token = "".join(secrets.choice(INVITE_CODE_CHARS) for _ in range(INVITE_CODE_LENGTH))
    expires_at = datetime.utcnow() + timedelta(days=max(1, payload.expires_in_days))

    link = FamilyInviteLink(
        space_id=current_member.space_id,
        token=token,
        role=payload.role,
        created_by=current_user.id,
        expires_at=expires_at,
        max_uses=payload.max_uses,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


@router.get("/invites/links", response_model=List[InviteLinkResponse])
def list_invite_links(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can list invite links"
        )

    now = datetime.utcnow()
    links = (
        db.query(FamilyInviteLink)
        .filter(
            FamilyInviteLink.space_id == current_member.space_id,
            FamilyInviteLink.revoked_at.is_(None),
            FamilyInviteLink.expires_at > now,
        )
        .order_by(FamilyInviteLink.id.desc())
        .all()
    )
    return links


@router.get("/invites/link/{token}", response_model=InviteLinkInspectResponse)
def inspect_invite_link(
    token: str,
    db: Session = Depends(get_db)
):
    link = db.query(FamilyInviteLink).filter(FamilyInviteLink.token == token).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite link not found"
        )

    now = datetime.utcnow()
    is_expired = link.expires_at <= now
    is_revoked = link.revoked_at is not None
    is_maxed = link.max_uses is not None and link.use_count >= link.max_uses
    if is_expired or is_revoked or is_maxed:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Invite link is no longer active"
        )

    space = db.query(FamilySpace).filter(FamilySpace.id == link.space_id).first()
    inviter = db.query(User).filter(User.id == link.created_by).first() if link.created_by else None
    inviter_name = (
        f"{inviter.firstname} {inviter.surname}".strip() if inviter else "Family Manager"
    )

    return InviteLinkInspectResponse(
        token=link.token,
        space_name=space.name if space else "Family Space",
        inviter_name=inviter_name,
        role=link.role,
        expires_at=link.expires_at,
        is_valid=True,
    )


@router.post("/invites/link/{token}/join", response_model=FamilyMemberResponse)
def join_via_invite_link(
    token: str,
    payload: Optional[JoinRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    link = db.query(FamilyInviteLink).filter(FamilyInviteLink.token == token).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite link not found"
        )

    now = datetime.utcnow()
    if link.revoked_at is not None or link.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite link is expired or revoked"
        )
    if link.max_uses is not None and link.use_count >= link.max_uses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite link has reached its maximum uses"
        )

    new_member = join_space(
        db,
        current_user,
        link.space_id,
        link.role,
        leave_current=bool(payload and payload.leave_current),
    )
    link.use_count += 1
    db.commit()
    db.refresh(new_member)
    announce_member(db, new_member, current_user, "joined via invite link")
    return new_member


@router.delete("/invites/link/{token}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite_link(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    current_member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
    if not current_member or current_member.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only space managers can revoke invite links"
        )

    link = db.query(FamilyInviteLink).filter(
        FamilyInviteLink.token == token,
        FamilyInviteLink.space_id == current_member.space_id,
    ).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite link not found"
        )

    link.revoked_at = datetime.utcnow()
    db.commit()
    return None
