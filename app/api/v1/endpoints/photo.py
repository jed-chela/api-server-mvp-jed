from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List

from app.database.deps import get_db, get_current_user
from app.models.user import User
from app.models.family import FamilyMember
from app.models.photo import Album, Photo
from app.schemas.photo import AlbumCreate, AlbumResponse, AlbumUpdate, PhotoResponse
from app.services.settings_service import require_photo_access, require_photo_changes
from app.services.upload_service import delete_image, save_image

router = APIRouter(
    prefix="/albums", tags=["Albums & Photos"], dependencies=[Depends(require_photo_access)]
)
CHANGES = [Depends(require_photo_changes)]


def get_user_space_id(db: Session, user_id: int) -> int:
    member = db.query(FamilyMember).filter(FamilyMember.user_id == user_id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of any family space"
        )
    return member.space_id


@router.get("/", response_model=List[AlbumResponse])
def get_albums(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    albums = db.query(Album).filter(Album.space_id == space_id).all()
    return albums


@router.post("/", response_model=AlbumResponse, status_code=status.HTTP_201_CREATED, dependencies=CHANGES)
def create_album(
    payload: AlbumCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    db_album = Album(
        space_id=space_id,
        name=payload.name,
        description=payload.description,
        created_by=current_user.id
    )
    db.add(db_album)
    db.commit()
    db.refresh(db_album)
    return db_album


@router.put("/{album_id}", response_model=AlbumResponse, dependencies=CHANGES)
def rename_album(
    album_id: int,
    payload: AlbumUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    album = db.query(Album).filter(Album.id == album_id, Album.space_id == space_id).first()
    if not album:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Album not found"
        )
    name = payload.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The album needs a name"
        )
    # Albums are picked by name when uploading
    taken = db.query(Album).filter(
        Album.space_id == space_id,
        Album.id != album.id,
        func.lower(Album.name) == name.lower()
    ).first()
    if taken:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your family already has an album with that name"
        )
    album.name = name
    db.commit()
    db.refresh(album)
    return album


@router.post("/{album_id}/photos", response_model=PhotoResponse, status_code=status.HTTP_201_CREATED, dependencies=CHANGES)
def upload_photo(
    album_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    album = db.query(Album).filter(Album.id == album_id, Album.space_id == space_id).first()
    if not album:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Album not found in family space"
        )

    db_photo = Photo(
        album_id=album_id,
        file_path=save_image(file, "photos"),
        uploaded_by=current_user.id
    )
    db.add(db_photo)
    db.commit()
    db.refresh(db_photo)
    return db_photo


@router.delete("/{album_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CHANGES)
def delete_album(
    album_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    album = db.query(Album).filter(Album.id == album_id, Album.space_id == space_id).first()
    if not album:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Album not found"
        )

    files = [photo.file_path for photo in album.photos]
    db.delete(album)
    db.commit()
    for path in files:
        delete_image(path, "photos")
    return None


@router.delete("/{album_id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CHANGES)
def delete_photo(
    album_id: int,
    photo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    space_id = get_user_space_id(db, current_user.id)
    album = db.query(Album).filter(Album.id == album_id, Album.space_id == space_id).first()
    if not album:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Album not found"
        )

    photo = db.query(Photo).filter(Photo.id == photo_id, Photo.album_id == album.id).first()
    if not photo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Photo not found"
        )

    path = photo.file_path
    db.delete(photo)
    db.commit()
    delete_image(path, "photos")
    return None
