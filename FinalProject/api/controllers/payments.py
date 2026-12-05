from fastapi import HTTPException, Response, status
from sqlalchemy import select, update as sql_update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.orders import Order
from ..models.payments import Payment
from ..schemas import payments as schema


def _database_error(error: SQLAlchemyError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST, detail=str(getattr(error, "orig", error))
    )


def _find_by_order_id(db: Session, order_id: int):
    try:
        return db.scalar(select(Payment).where(Payment.order_id == order_id))
    except SQLAlchemyError as e:
        raise _database_error(e) from e


def _duplicate_payment() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail="A payment already exists for this order"
    )


def _save_payment(db: Session, payment: Payment) -> schema.Payment:
    db.flush()
    if payment.transaction_status.lower() in {"completed", "paid"}:
        db.execute(
            sql_update(Order)
            .where(Order.id == payment.order_id, Order.order_status == "Pending")
            .values(order_status="Confirmed")
        )
    response = schema.Payment.model_validate(payment)
    db.commit()
    return response


def create(db: Session, request: schema.PaymentCreate):
    try:
        order = db.get(Order, request.order_id, with_for_update=True)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        if _find_by_order_id(db, request.order_id) is not None:
            raise _duplicate_payment()

        fields = request.model_dump(exclude_unset=True)
        fields.setdefault("transaction_status", request.transaction_status)
        payment = Payment(**fields)
        db.add(payment)
        return _save_payment(db, payment)
    except IntegrityError as e:
        db.rollback()
        # A concurrent insert can win after the duplicate lookup.
        if _find_by_order_id(db, request.order_id) is not None:
            raise _duplicate_payment() from e
        raise _database_error(e) from e
    except SQLAlchemyError as e:
        db.rollback()
        raise _database_error(e) from e
    except Exception:
        db.rollback()
        raise


def read_all(db: Session):
    try:
        return db.scalars(select(Payment)).all()
    except SQLAlchemyError as e:
        raise _database_error(e) from e


def read_one(db: Session, item_id: int):
    try:
        payment = db.get(Payment, item_id)
    except SQLAlchemyError as e:
        raise _database_error(e) from e
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment


def read_by_order_id(db: Session, order_id: int):
    payment = _find_by_order_id(db, order_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment


def update(db: Session, item_id: int, request: schema.PaymentUpdate):
    try:
        payment = db.get(Payment, item_id, with_for_update=True)
        if payment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

        changes = request.model_dump(exclude_unset=True)
        if {"payment_type", "card_information"} & changes.keys():
            schema.validate_card_information(
                changes.get("payment_type", payment.payment_type),
                changes.get("card_information", payment.card_information),
            )
        for field, value in changes.items():
            setattr(payment, field, value)
        return _save_payment(db, payment)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    except SQLAlchemyError as e:
        db.rollback()
        raise _database_error(e) from e
    except HTTPException:
        db.rollback()
        raise


def delete(db: Session, item_id: int):
    payment = read_one(db, item_id)
    try:
        db.delete(payment)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise _database_error(e) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
