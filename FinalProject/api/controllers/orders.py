from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from ..models.customers import Customer
from ..models.menu_items import MenuItem
from ..models.order_details import OrderDetail
from ..models.orders import Order
from ..models.promotions import Promotion
from .inventory import adjust_inventory
from ..schemas import orders as schema


def _new_tracking_number() -> str:
    return f"OROS-{uuid4().hex.upper()}"


def _save_order(db: Session, order: Order) -> schema.Order:
    db.flush()
    response = schema.Order.model_validate(order)
    db.commit()
    return response


def create(db: Session, request: schema.OrderCreate):
    order_data = request.model_dump()
    order_data["tracking_number"] = request.tracking_number or _new_tracking_number()
    order = Order(**order_data)
    try:
        db.add(order)
        return _save_order(db, order)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e


def read_all(
    db: Session, start_date: date | None = None, end_date: date | None = None
):
    try:
        query = select(Order).options(selectinload(Order.order_details))
        if start_date is not None:
            query = query.where(Order.order_date >= datetime.combine(start_date, time.min))
        if end_date is not None:
            query = query.where(
                Order.order_date < datetime.combine(end_date + timedelta(days=1), time.min)
            )
        return db.scalars(query.order_by(Order.order_date, Order.id)).all()
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e


def read_one(db: Session, item_id: int):
    try:
        order = db.get(Order, item_id)
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    return order


def update(db: Session, item_id: int, request: schema.OrderUpdate):
    order = read_one(db, item_id)
    try:
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(order, field, value)
        return _save_order(db, order)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e


def delete(db: Session, item_id: int):
    order = read_one(db, item_id)
    try:
        db.delete(order)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _build_order_details(db: Session, items: list[schema.GuestOrderItemCreate]):
    menu_item_ids = {item.menu_item_id for item in items}
    menu_items = db.scalars(select(MenuItem).where(MenuItem.id.in_(menu_item_ids)))
    prices = {item.id: item.price for item in menu_items}
    details = []
    for item in items:
        if item.menu_item_id not in prices:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Menu item {item.menu_item_id} not found",
            )
        details.append(
            OrderDetail(
                menu_item_id=item.menu_item_id,
                amount=item.amount,
                item_price=prices[item.menu_item_id],
            )
        )
    return details


def _promotion_discount(db: Session, promotion_id: int) -> Decimal:
    promotion = db.get(Promotion, promotion_id)
    if promotion is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promotion not found")
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if promotion.expiration_date <= now_utc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Promotion has expired")
    return promotion.discount_amount


def guest_checkout(db: Session, request: schema.GuestCheckoutCreate):
    try:
        promotion_id = request.promotion_id
        if request.promotion_code is not None:
            if promotion_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Provide promotion_id or promotion_code, not both",
                )
            promotion = db.scalar(
                select(Promotion).where(
                    Promotion.promotion_code == request.promotion_code.strip().upper()
                )
            )
            if promotion is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Promotion not found"
                )
            promotion_id = promotion.id

        details = _build_order_details(db, request.items)
        total_price = sum((line.item_price * line.amount for line in details), Decimal("0.00"))
        if promotion_id is not None:
            discount = _promotion_discount(db, promotion_id)
            total_price = max(Decimal("0.00"), total_price - discount)
        quantities: dict[int, int] = {}
        for item in request.items:
            quantities[item.menu_item_id] = quantities.get(item.menu_item_id, 0) + item.amount
        adjust_inventory(db, {}, quantities)

        order = Order(
            customer=Customer(
                name=request.name, phone=request.phone, address=request.address, email=request.email
            ),
            promotion_id=promotion_id,
            tracking_number=_new_tracking_number(),
            order_status="Pending",
            total_price=total_price,
            order_details=details,
        )
        db.add(order)
        return _save_order(db, order)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    except Exception:
        db.rollback()
        raise


def track_by_number(db: Session, tracking_number: str):
    try:
        order = db.scalar(
            select(Order)
            .options(selectinload(Order.order_details))
            .where(Order.tracking_number == tracking_number)
        )
    except SQLAlchemyError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return schema.OrderTrackingResponse.model_validate(order)


def update_status(db: Session, item_id: int, request: schema.OrderStatusUpdate):
    return update(db, item_id, schema.OrderUpdate(order_status=request.order_status))
