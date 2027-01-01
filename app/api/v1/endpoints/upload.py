from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import BaseModel

from app.database.deps import get_current_user
from app.models.user import User
from app.services.upload_service import save_image

router = APIRouter(prefix="/uploads", tags=["Uploads"])


class UploadResponse(BaseModel):
    url: str


@router.post("/", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Store a photo for a chat or support message, a receipt or a group picture."""
    return UploadResponse(url=save_image(file, "uploads"))
