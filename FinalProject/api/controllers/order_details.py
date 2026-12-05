from fastapi import HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.order_details import OrderDetail
from ..schemas.order_details import OrderDetailCreate, OrderDetailUpdate


def create(db: Session, request: OrderDetailCreate):
    item = OrderDetail(**request.model_dump(exclude_unset=True))
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return item


def read_all(db: Session):
    try:
        return db.query(OrderDetail).all()
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e


def read_one(db: Session, item_id: int):
    try:
        item = db.get(OrderDetail, item_id)
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    return item


def update(db: Session, item_id: int, request: OrderDetailUpdate):
    item = read_one(db, item_id)
    try:
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        db.commit()
        db.refresh(item)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return item


def delete(db: Session, item_id: int):
    item = read_one(db, item_id)
    try:
        db.delete(item)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
