from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..controllers import orders as controller
from ..dependencies.database import get_db
from ..schemas import orders as schema

router = APIRouter(tags=["Orders"], prefix="/orders")


@router.post("/", response_model=schema.Order)
def create(request: schema.OrderCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Order])
def read_all(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=400, detail="start_date must be on or before end_date"
        )
    return controller.read_all(db, start_date=start_date, end_date=end_date)


@router.post("/guest-checkout", response_model=schema.Order, status_code=status.HTTP_201_CREATED)
def guest_checkout(request: schema.GuestCheckoutCreate, db: Session = Depends(get_db)):
    return controller.guest_checkout(db=db, request=request)


@router.get("/track/{tracking_number}", response_model=schema.OrderTrackingResponse)
def track_by_number(tracking_number: str, db: Session = Depends(get_db)):
    return controller.track_by_number(db=db, tracking_number=tracking_number)


@router.get("/{item_id}", response_model=schema.Order)
def read_one(item_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db, item_id=item_id)


@router.put("/{item_id}", response_model=schema.Order)
def update(item_id: int, request: schema.OrderUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, request=request, item_id=item_id)


@router.patch("/{item_id}/status", response_model=schema.Order)
def update_status(item_id: int, request: schema.OrderStatusUpdate, db: Session = Depends(get_db)):
    return controller.update_status(db=db, item_id=item_id, request=request)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete(item_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, item_id=item_id)
