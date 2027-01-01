import os
import uuid
from typing import Annotated, Optional

from fastapi import HTTPException, UploadFile, status
from pydantic import StringConstraints

STATIC_DIR = "static"
MAX_IMAGE_BYTES = 15 * 1024 * 1024

# Only a path returned by POST /uploads/, never an outside address: every
# member's phone loads it.
UploadUrl = Annotated[
    str, StringConstraints(pattern=r"^/static/uploads/[0-9a-f-]{36}\.(jpg|png|gif|webp)$")
]


def _image_extension(content: bytes) -> Optional[str]:
    """Go by the content: the name and type are whatever the sender claims."""
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


def save_image(file: UploadFile, folder: str) -> str:
    content = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The photo is larger than 15 MB",
        )
    ext = _image_extension(content)
    if not ext:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed: JPEG, PNG, GIF, WebP",
        )
    filename = f"{uuid.uuid4()}{ext}"
    os.makedirs(os.path.join(STATIC_DIR, folder), exist_ok=True)
    with open(os.path.join(STATIC_DIR, folder, filename), "wb") as buffer:
        buffer.write(content)
    return f"/static/{folder}/{filename}"


def delete_image(url: Optional[str], folder: str) -> None:
    if not url or not url.startswith(f"/static/{folder}/"):
        return
    try:
        os.remove(os.path.join(STATIC_DIR, folder, os.path.basename(url)))
    except OSError:
        pass
