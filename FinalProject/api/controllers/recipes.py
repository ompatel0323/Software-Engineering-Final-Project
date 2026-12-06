from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.recipes import Recipe
from ..schemas.recipes import RecipeCreate, RecipeUpdate


def create(db: Session, request: RecipeCreate):
    recipe = Recipe(**request.model_dump())
    try:
        db.add(recipe)
        db.commit()
        db.refresh(recipe)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return recipe


def read_all(db: Session, menu_item_id: int | None = None):
    query = select(Recipe).order_by(Recipe.id)
    if menu_item_id is not None:
        query = query.where(Recipe.menu_item_id == menu_item_id)
    return db.scalars(query).all()


def read_one(db: Session, item_id: int):
    recipe = db.get(Recipe, item_id)
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    return recipe


def update(db: Session, item_id: int, request: RecipeUpdate):
    recipe = read_one(db, item_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(recipe, field, value)
    try:
        db.commit()
        db.refresh(recipe)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return recipe


def delete(db: Session, item_id: int):
    recipe = read_one(db, item_id)
    try:
        db.delete(recipe)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
