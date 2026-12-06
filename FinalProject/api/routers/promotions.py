from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..controllers import promotions as controller
from ..dependencies.database import get_db
from ..schemas import promotions as schema

router = APIRouter(
    tags=["Promotions & Promo Codes"], prefix="/promotions"
)


@router.post("/", response_model=schema.Promotion, status_code=status.HTTP_201_CREATED)
def create(request: schema.PromotionCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Promotion])
def read_all(db: Session = Depends(get_db)):
    return controller.read_all(db)


@router.get("/validate/{promotion_code}", response_model=schema.Promotion)
def validate(promotion_code: str, db: Session = Depends(get_db)):
    return controller.read_by_code(db=db, promotion_code=promotion_code)


@router.get("/{item_id}", response_model=schema.Promotion)
def read_one(item_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db=db, item_id=item_id)


@router.put("/{item_id}", response_model=schema.Promotion)
@router.patch("/{item_id}", response_model=schema.Promotion)
def update(item_id: int, request: schema.PromotionUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, item_id=item_id, request=request)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete(item_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, item_id=item_id)
