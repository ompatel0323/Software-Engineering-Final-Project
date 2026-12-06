from datetime import datetime, timezone

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.promotions import Promotion
from ..schemas.promotions import PromotionCreate, PromotionUpdate


def create(db: Session, request: PromotionCreate):
    promotion = Promotion(**request.model_dump())
    try:
        db.add(promotion)
        db.commit()
        db.refresh(promotion)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return promotion


def read_all(db: Session):
    return db.scalars(select(Promotion).order_by(Promotion.id)).all()


def read_one(db: Session, item_id: int):
    promotion = db.get(Promotion, item_id)
    if promotion is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promotion not found")
    return promotion


def read_by_code(db: Session, promotion_code: str):
    promotion = db.scalar(
        select(Promotion).where(Promotion.promotion_code == promotion_code.strip().upper())
    )
    if promotion is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promotion not found")
    if promotion.expiration_date <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Promotion has expired")
    return promotion


def update(db: Session, item_id: int, request: PromotionUpdate):
    promotion = read_one(db, item_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(promotion, field, value)
    try:
        db.commit()
        db.refresh(promotion)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return promotion


def delete(db: Session, item_id: int):
    promotion = read_one(db, item_id)
    try:
        db.delete(promotion)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
