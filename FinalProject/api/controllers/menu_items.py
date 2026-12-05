from typing import Optional

from fastapi import HTTPException, Response, status
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.menu_items import MenuItem
from ..schemas.menu_items import MenuItemCreate, MenuItemUpdate


def create(db: Session, request: MenuItemCreate):
    try:
        item = MenuItem(**request.model_dump(exclude_unset=True))
        db.add(item)
        db.commit()
        db.refresh(item)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return item


def read_all(
    db: Session, food_category: Optional[str] = None, search: Optional[str] = None
):
    try:
        query = db.query(MenuItem)
        if food_category is not None:
            query = query.filter(func.lower(MenuItem.food_category) == food_category.lower())
        if search:
            query = query.filter(
                or_(
                    MenuItem.dish_name.icontains(search, autoescape=True),
                    MenuItem.ingredients.icontains(search, autoescape=True),
                )
            )
        return query.all()
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e


def read_one(db: Session, item_id: int):
    try:
        item = db.get(MenuItem, item_id)
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    return item


def update(db: Session, item_id: int, request: MenuItemUpdate):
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
