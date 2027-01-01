from pydantic import BaseModel
from datetime import date as date_type, datetime
from typing import List, Optional
from app.schemas.user import UserResponse
from app.services.upload_service import UploadUrl


class ExpenseBase(BaseModel):
    name: str
    amount: float
    expense_date: date_type
    category: Optional[str] = None
    details: Optional[str] = None
    expense_time: Optional[str] = None  # e.g. "18:00"
    receipt_url: Optional[UploadUrl] = None  # from POST /uploads/
    paid_by: Optional[int] = None  # defaults to whoever adds the expense


class ExpenseCreate(ExpenseBase):
    pass


class ExpenseResponse(ExpenseBase):
    id: int
    budget_id: int
    created_by: Optional[int] = None
    created_at: datetime
    creator: Optional[UserResponse] = None
    payer: Optional[UserResponse] = None

    class Config:
        from_attributes = True


class BudgetBase(BaseModel):
    name: str
    total_limit: float = 0.0


class BudgetCreate(BudgetBase):
    pass


class BudgetResponse(BudgetBase):
    id: int
    space_id: int
    spend: float
    remaining: float
    created_at: datetime
    expenses: List[ExpenseResponse] = []

    class Config:
        from_attributes = True
