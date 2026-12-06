from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models.orders import Order
from ..models.payments import Payment
from ..schemas.reports import SalesPeriod, SalesReport


def _period_label(order_date: datetime, period: str) -> str:
    if period == "year":
        return order_date.strftime("%Y")
    if period == "month":
        return order_date.strftime("%Y-%m")
    return order_date.strftime("%Y-%m-%d")


def sales_report(
    db: Session,
    start_date: date | None,
    end_date: date | None,
    period: str,
) -> SalesReport:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date must be on or before end_date",
        )
    if period not in {"day", "month", "year"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="period must be day, month, or year",
        )

    query = (
        select(Order)
        .join(Payment, Payment.order_id == Order.id)
        .where(func.lower(func.trim(Payment.transaction_status)).in_(("completed", "paid")))
        .options(selectinload(Order.order_details))
        .order_by(Order.order_date)
    )
    if start_date is not None:
        query = query.where(Order.order_date >= datetime.combine(start_date, time.min))
    if end_date is not None:
        query = query.where(
            Order.order_date < datetime.combine(end_date + timedelta(days=1), time.min)
        )
    orders = db.scalars(query).all()

    buckets: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {
            "food_revenue": Decimal("0.00"),
            "order_revenue": Decimal("0.00"),
            "order_count": 0,
        }
    )
    total_food_revenue = Decimal("0.00")
    total_order_revenue = Decimal("0.00")
    for order in orders:
        label = _period_label(order.order_date, period)
        food_revenue = sum(
            (detail.item_price * detail.amount for detail in order.order_details),
            Decimal("0.00"),
        )
        buckets[label]["food_revenue"] += food_revenue
        buckets[label]["order_revenue"] += order.total_price
        buckets[label]["order_count"] += 1
        total_food_revenue += food_revenue
        total_order_revenue += order.total_price

    sales = [
        SalesPeriod(period=label, **totals)
        for label, totals in sorted(buckets.items())
    ]
    return SalesReport(
        start_date=start_date,
        end_date=end_date,
        period=period,
        total_food_revenue=total_food_revenue,
        total_order_revenue=total_order_revenue,
        order_count=len(orders),
        sales=sales,
    )
