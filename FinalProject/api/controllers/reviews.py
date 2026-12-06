from collections import defaultdict

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from ..models.customers import Customer
from ..models.menu_items import MenuItem
from ..models.order_details import OrderDetail
from ..models.orders import Order
from ..models.reviews import Review
from ..schemas.reviews import ReviewCreate, ReviewUpdate


def _validate_review_targets(db: Session, customer_id: int, order_id: int, menu_item_id: int):
    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if db.get(MenuItem, menu_item_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found")
    if order.customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The order does not belong to this customer",
        )
    has_ordered_item = db.scalar(
        select(OrderDetail.id).where(
            OrderDetail.order_id == order_id,
            OrderDetail.menu_item_id == menu_item_id,
        )
    )
    if has_ordered_item is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reviews are only allowed for items in the order",
        )


def create(db: Session, request: ReviewCreate):
    _validate_review_targets(db, request.customer_id, request.order_id, request.menu_item_id)
    review = Review(**request.model_dump())
    try:
        db.add(review)
        db.commit()
        db.refresh(review)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return review


def read_all(db: Session):
    return db.scalars(
        select(Review).options(selectinload(Review.menu_item)).order_by(Review.id)
    ).all()


def read_one(db: Session, item_id: int):
    review = db.get(Review, item_id)
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    return review


def update(db: Session, item_id: int, request: ReviewUpdate):
    review = read_one(db, item_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(review, field, value)
    try:
        db.commit()
        db.refresh(review)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return review


def delete(db: Session, item_id: int):
    review = read_one(db, item_id)
    try:
        db.delete(review)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def dish_summary(db: Session):
    menu_items = db.scalars(select(MenuItem).order_by(MenuItem.id)).all()
    details = db.execute(select(OrderDetail.menu_item_id, OrderDetail.order_id)).all()
    reviews = db.scalars(select(Review)).all()

    orders_by_item: dict[int, set[int]] = defaultdict(set)
    for menu_item_id, order_id in details:
        orders_by_item[menu_item_id].add(order_id)

    reviews_by_item: dict[int, list[Review]] = defaultdict(list)
    for review in reviews:
        if review.menu_item_id is not None:
            reviews_by_item[review.menu_item_id].append(review)

    return [
        {
            "menu_item_id": item.id,
            "dish_name": item.dish_name,
            "order_count": len(orders_by_item[item.id]),
            "review_count": len(reviews_by_item[item.id]),
            "average_score": (
                sum(review.score for review in reviews_by_item[item.id])
                / len(reviews_by_item[item.id])
                if reviews_by_item[item.id]
                else None
            ),
            "low_rated_reviews": [
                {
                    "score": review.score,
                    "review_text": review.review_text,
                    "order_id": review.order_id,
                }
                for review in reviews_by_item[item.id]
                if review.score <= 2
            ],
        }
        for item in menu_items
    ]
