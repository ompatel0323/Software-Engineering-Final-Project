from fastapi import HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.menu_items import MenuItem
from ..models.order_details import OrderDetail
from ..models.orders import Order
from ..schemas.order_details import OrderDetailCreate, OrderDetailUpdate
from .inventory import adjust_inventory


def create(db: Session, request: OrderDetailCreate):
    try:
        if db.get(Order, request.order_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        menu_item = db.get(MenuItem, request.menu_item_id)
        if menu_item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found"
            )
        adjust_inventory(db, {}, {menu_item.id: request.amount})
        item = OrderDetail(
            order_id=request.order_id,
            menu_item_id=menu_item.id,
            amount=request.amount,
            item_price=menu_item.price,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
    except HTTPException:
        db.rollback()
        raise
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
    changes = request.model_dump(exclude_unset=True)
    try:
        menu_item_id = changes.get("menu_item_id", item.menu_item_id)
        amount = changes.get("amount", item.amount)
        menu_item = db.get(MenuItem, menu_item_id)
        if menu_item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found"
            )
        if menu_item_id != item.menu_item_id or amount != item.amount:
            adjust_inventory(
                db,
                {item.menu_item_id: item.amount},
                {menu_item_id: amount},
            )
        item.menu_item_id = menu_item_id
        item.amount = amount
        item.item_price = menu_item.price
        db.commit()
        db.refresh(item)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return item


def delete(db: Session, item_id: int):
    item = read_one(db, item_id)
    try:
        adjust_inventory(db, {item.menu_item_id: item.amount}, {})
        db.delete(item)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(e, "orig", e))
        ) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
