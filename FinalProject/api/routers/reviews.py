from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..controllers import reviews as controller
from ..dependencies.database import get_db
from ..schemas import reviews as schema

router = APIRouter(
    tags=["Customer Ratings & Complaints"], prefix="/reviews"
)


@router.post("/", response_model=schema.Review, status_code=status.HTTP_201_CREATED)
def create(request: schema.ReviewCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Review])
def read_all(db: Session = Depends(get_db)):
    return controller.read_all(db)


@router.get("/dishes/summary")
def dish_summary(db: Session = Depends(get_db)):
    return controller.dish_summary(db)


@router.get("/{item_id}", response_model=schema.Review)
def read_one(item_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db=db, item_id=item_id)


@router.put("/{item_id}", response_model=schema.Review)
@router.patch("/{item_id}", response_model=schema.Review)
def update(item_id: int, request: schema.ReviewUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, item_id=item_id, request=request)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete(item_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, item_id=item_id)
