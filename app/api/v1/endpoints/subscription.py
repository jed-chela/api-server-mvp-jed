import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.deps import get_db, get_current_user
from app.models.user import User
from app.models.subscription import Subscription
from app.schemas.subscription import (
    CurrentPlanResponse,
    SubscriptionResponse,
    SubscriptionVerifyRequest,
)
from app.services import paystack_service

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


def _require_paystack() -> None:
    if not settings.PAYSTACK_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payments are not configured",
        )


def _find(db: Session, reference: str) -> Subscription | None:
    return db.query(Subscription).filter(Subscription.reference == reference).first()


def _activate_once(db: Session, user: User, transaction: dict, plan) -> Subscription:
    # The app and the webhook can report the same payment at the same time.
    user_id = user.id
    try:
        return paystack_service.activate(db, user_id, transaction, plan)
    except IntegrityError:
        db.rollback()
        return _find(db, transaction["reference"])


@router.get("/current", response_model=CurrentPlanResponse)
def get_current_plan(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    active = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == current_user.id,
            Subscription.status == "active",
            Subscription.expires_at > datetime.utcnow(),
        )
        .order_by(Subscription.expires_at.desc())
        .first()
    )
    ready = settings.PAYSTACK_SECRET_KEY and settings.PAYSTACK_PUBLIC_KEY
    return CurrentPlanResponse(
        plan_type=active.plan_type if active else "free",
        expires_at=active.expires_at if active else None,
        paystack_public_key=settings.PAYSTACK_PUBLIC_KEY if ready else None,
    )


@router.post("/verify", response_model=SubscriptionResponse)
def verify_subscription(
    payload: SubscriptionVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_paystack()

    existing = _find(db, payload.reference)
    if existing:
        if existing.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This payment has already been used",
            )
        return existing

    try:
        transaction = paystack_service.fetch_transaction(payload.reference)
    except paystack_service.PaystackUnavailable:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Paystack. Please try again.",
        )

    plan = paystack_service.paid_plan(transaction, current_user.email)
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment could not be verified",
        )

    return _activate_once(db, current_user, transaction, plan)


def _handle_event(db: Session, event: dict) -> None:
    if event.get("event") != "charge.success":
        return

    transaction = event.get("data") or {}
    if not transaction.get("reference") or _find(db, transaction["reference"]):
        return

    email = (transaction.get("customer") or {}).get("email") or ""
    user = db.query(User).filter(User.email == email).first()
    plan = paystack_service.paid_plan(transaction, email)
    if user and plan:
        _activate_once(db, user, transaction, plan)


@router.post("/webhook")
async def paystack_webhook(request: Request, db: Session = Depends(get_db)):
    _require_paystack()

    body = await request.body()
    if not paystack_service.is_valid_signature(
        body, request.headers.get("x-paystack-signature", "")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature",
        )

    await run_in_threadpool(_handle_event, db, json.loads(body))
    return {"status": "success"}
