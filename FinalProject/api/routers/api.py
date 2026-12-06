import secrets
from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..dependencies.database import get_db
from ..models import (
    Ingredient,
    MenuCategory,
    MenuItem,
    MenuItemIngredient,
    Order,
    OrderItem,
    Payment,
    PromoCode,
    Review,
)
from ..schemas import api as schema

router = APIRouter()
CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ORDER_STATUSES = {"pending", "preparing", "out_for_delivery", "completed", "cancelled"}


def _not_found(entity: str):
    raise HTTPException(status_code=404, detail=f"{entity} not found")


def _commit(db: Session):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Record conflicts with existing data") from exc


def _get_or_404(db: Session, model, item_id: int, entity: str):
    record = db.get(model, item_id)
    if record is None:
        _not_found(entity)
    return record


def _apply_fields(record, payload, nullable_fields=()):
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is None and key not in nullable_fields:
            raise HTTPException(status_code=422, detail=f"{key} cannot be null")
        setattr(record, key, value)


def _reject_nulls(changes, fields):
    for field in fields:
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")


def _delete_record(db: Session, record):
    db.delete(record)
    _commit(db)


def _lookup_promo(db: Session, code: str | None):
    if not code:
        return None
    promo = db.query(PromoCode).filter(func.upper(PromoCode.code) == code.strip().upper()).first()
    if promo is None:
        raise HTTPException(status_code=400, detail="Promo code is invalid")
    now = datetime.now(timezone.utc)
    expires_at = promo.expires_at
    if not promo.is_active:
        raise HTTPException(status_code=400, detail="Promo code is inactive")
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            raise HTTPException(status_code=400, detail="Promo code has expired")
    return promo


def _discount_for(subtotal: Decimal, promo: PromoCode | None) -> Decimal:
    if promo is None:
        return ZERO
    if promo.discount_percent is not None:
        discount = subtotal * Decimal(promo.discount_percent) / Decimal("100")
    else:
        discount = Decimal(promo.discount_amount or 0)
    return min(discount, subtotal).quantize(CENT)


def _validate_delivery(order_type: str, address: str | None):
    if order_type == "delivery" and not (address and address.strip()):
        raise HTTPException(status_code=422, detail="delivery_address is required for delivery orders")
    if order_type == "takeout" and address:
        raise HTTPException(status_code=422, detail="delivery_address is only valid for delivery orders")


def _reserve_items(db: Session, requested_items: list[schema.CheckoutItem]):
    menu_items = {}
    required_by_ingredient: dict[int, Decimal] = {}
    for request_item in requested_items:
        menu_item = db.get(MenuItem, request_item.menu_item_id)
        if menu_item is None or not menu_item.is_available:
            raise HTTPException(
                status_code=404,
                detail=f"Available menu item {request_item.menu_item_id} not found",
            )
        menu_items[menu_item.id] = menu_item
        recipes = (
            db.query(MenuItemIngredient)
            .filter(MenuItemIngredient.menu_item_id == menu_item.id)
            .all()
        )
        for recipe in recipes:
            required_by_ingredient[recipe.ingredient_id] = (
                required_by_ingredient.get(recipe.ingredient_id, Decimal("0"))
                + Decimal(recipe.quantity_required) * request_item.quantity
            )

    ingredients = {
        ingredient.id: ingredient
        for ingredient in db.query(Ingredient)
        .filter(Ingredient.id.in_(required_by_ingredient.keys()))
        .order_by(Ingredient.id)
        .with_for_update()
        .all()
    } if required_by_ingredient else {}
    shortages = []
    for ingredient_id, required in required_by_ingredient.items():
        ingredient = ingredients.get(ingredient_id)
        available = Decimal(ingredient.stock_quantity) if ingredient else Decimal("0")
        if available < required:
            shortages.append(
                {
                    "ingredient_id": ingredient_id,
                    "ingredient": ingredient.name if ingredient else None,
                    "required": str(required),
                    "available": str(available),
                }
            )
    if shortages:
        db.rollback()
        for shortage in shortages:
            ingredient = db.get(Ingredient, shortage["ingredient_id"])
            if ingredient is not None:
                ingredient.low_stock_alert = True
        db.commit()
        raise HTTPException(
            status_code=400,
            detail={"message": "Insufficient ingredient inventory", "shortages": shortages},
        )

    for ingredient_id, required in required_by_ingredient.items():
        ingredient = ingredients[ingredient_id]
        ingredient.stock_quantity = Decimal(ingredient.stock_quantity) - required
        ingredient.low_stock_alert = (
            Decimal(ingredient.stock_quantity) <= Decimal(ingredient.reorder_threshold)
        )

    lines = []
    for request_item in requested_items:
        menu_item = menu_items[request_item.menu_item_id]
        lines.append(
            OrderItem(
                menu_item_id=menu_item.id,
                quantity=request_item.quantity,
                unit_price=menu_item.price,
            )
        )
    return lines


def _release_order_items(db: Session, items: list[OrderItem]):
    for line in items:
        recipes = (
            db.query(MenuItemIngredient)
            .filter(MenuItemIngredient.menu_item_id == line.menu_item_id)
            .all()
        )
        for recipe in recipes:
            ingredient = db.get(Ingredient, recipe.ingredient_id)
            if ingredient is None:
                continue
            ingredient.stock_quantity = (
                Decimal(ingredient.stock_quantity)
                + Decimal(recipe.quantity_required) * line.quantity
            )
            ingredient.low_stock_alert = (
                Decimal(ingredient.stock_quantity) <= Decimal(ingredient.reorder_threshold)
            )


def _recalculate_order(order: Order):
    order.subtotal = sum(
        (Decimal(line.unit_price) * line.quantity for line in order.items), ZERO
    ).quantize(CENT)
    order.discount_total = _discount_for(order.subtotal, order.promo_code)
    order.total_amount = (order.subtotal - order.discount_total).quantize(CENT)


def _create_order(db: Session, request: schema.CheckoutCreate):
    _validate_delivery(request.order_type, request.delivery_address)
    promo = _lookup_promo(db, request.promo_code)
    lines = _reserve_items(db, request.items)
    subtotal = sum(
        (Decimal(line.unit_price) * line.quantity for line in lines), ZERO
    ).quantize(CENT)
    discount = _discount_for(subtotal, promo)
    order = Order(
        tracking_number=secrets.token_urlsafe(10).replace("-", "").replace("_", "").upper(),
        guest_name=request.guest_name.strip(),
        guest_contact=request.guest_contact.strip(),
        order_type=request.order_type,
        delivery_address=request.delivery_address.strip() if request.delivery_address else None,
        status="pending",
        promo_code=promo,
        subtotal=subtotal,
        discount_total=discount,
        total_amount=(subtotal - discount).quantize(CENT),
        items=lines,
    )
    db.add(order)
    _commit(db)
    db.refresh(order)
    return order


def _date_range(db_query, start_date: date | None, end_date: date | None, column):
    if (start_date is None) != (end_date is None):
        raise HTTPException(status_code=400, detail="Both start_date and end_date are required")
    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise HTTPException(status_code=400, detail="start_date must be on or before end_date")
        db_query = db_query.filter(
            column >= datetime.combine(start_date, time.min),
            column <= datetime.combine(end_date, time.max),
        )
    return db_query


@router.get("/menu-categories/", response_model=list[schema.MenuCategoryOut], tags=["Menu"])
def list_categories(db: Session = Depends(get_db)):
    return db.query(MenuCategory).order_by(MenuCategory.id).all()


@router.post("/menu-categories/", response_model=schema.MenuCategoryOut, status_code=201, tags=["Menu"])
def create_category(request: schema.MenuCategoryCreate, db: Session = Depends(get_db)):
    record = MenuCategory(**request.model_dump())
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/menu-categories/{item_id}", response_model=schema.MenuCategoryOut, tags=["Menu"])
def get_category(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, MenuCategory, item_id, "Menu category")


@router.put("/menu-categories/{item_id}", response_model=schema.MenuCategoryOut, tags=["Menu"])
def update_category(item_id: int, request: schema.MenuCategoryUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, MenuCategory, item_id, "Menu category")
    _apply_fields(record, request, nullable_fields={"description"})
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/menu-categories/{item_id}", status_code=204, tags=["Menu"])
def delete_category(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, MenuCategory, item_id, "Menu category"))
    return Response(status_code=204)


@router.get("/menu-items/", response_model=list[schema.MenuItemOut], tags=["Menu"])
def list_menu_items(
    category_id: int | None = None,
    is_vegetarian: bool | None = None,
    is_available: bool | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(MenuItem)
    if category_id is not None:
        query = query.filter(MenuItem.category_id == category_id)
    if is_vegetarian is not None:
        query = query.filter(MenuItem.is_vegetarian == is_vegetarian)
    if is_available is not None:
        query = query.filter(MenuItem.is_available == is_available)
    return query.order_by(MenuItem.id).all()


@router.post("/menu-items/", response_model=schema.MenuItemOut, status_code=201, tags=["Menu"])
def create_menu_item(request: schema.MenuItemCreate, db: Session = Depends(get_db)):
    if db.get(MenuCategory, request.category_id) is None:
        _not_found("Menu category")
    record = MenuItem(**request.model_dump())
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/menu-items/{item_id}", response_model=schema.MenuItemOut, tags=["Menu"])
def get_menu_item(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, MenuItem, item_id, "Menu item")


@router.put("/menu-items/{item_id}", response_model=schema.MenuItemOut, tags=["Menu"])
def update_menu_item(item_id: int, request: schema.MenuItemUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, MenuItem, item_id, "Menu item")
    changes = request.model_dump(exclude_unset=True)
    if changes.get("category_id") is not None and db.get(MenuCategory, changes["category_id"]) is None:
        _not_found("Menu category")
    _apply_fields(record, request, nullable_fields={"description"})
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/menu-items/{item_id}", status_code=204, tags=["Menu"])
def delete_menu_item(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, MenuItem, item_id, "Menu item"))
    return Response(status_code=204)


@router.get("/promo-codes/validate/{code}", response_model=schema.PromoCodeOut, tags=["Promotions"])
def validate_promo_code(code: str, db: Session = Depends(get_db)):
    return _lookup_promo(db, code)


@router.get("/promo-codes/", response_model=list[schema.PromoCodeOut], tags=["Promotions"])
def list_promo_codes(db: Session = Depends(get_db)):
    return db.query(PromoCode).order_by(PromoCode.id).all()


@router.post("/promo-codes/", response_model=schema.PromoCodeOut, status_code=201, tags=["Promotions"])
def create_promo_code(request: schema.PromoCodeCreate, db: Session = Depends(get_db)):
    if bool(request.discount_percent) == bool(request.discount_amount):
        raise HTTPException(status_code=422, detail="Set exactly one discount type")
    values = request.model_dump()
    values["code"] = values["code"].strip().upper()
    record = PromoCode(**values)
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/promo-codes/{item_id}", response_model=schema.PromoCodeOut, tags=["Promotions"])
def get_promo_code(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, PromoCode, item_id, "Promo code")


@router.put("/promo-codes/{item_id}", response_model=schema.PromoCodeOut, tags=["Promotions"])
def update_promo_code(item_id: int, request: schema.PromoCodeUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, PromoCode, item_id, "Promo code")
    changes = request.model_dump(exclude_unset=True)
    effective_percent = changes.get("discount_percent", record.discount_percent)
    effective_amount = changes.get("discount_amount", record.discount_amount)
    if bool(effective_percent) == bool(effective_amount):
        raise HTTPException(status_code=422, detail="Set exactly one discount type")
    if "code" in changes and changes["code"] is not None:
        changes["code"] = changes["code"].strip().upper()
    _apply_fields(record, request, nullable_fields={"expires_at", "discount_percent", "discount_amount"})
    record.code = record.code.strip().upper()
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/promo-codes/{item_id}", status_code=204, tags=["Promotions"])
def delete_promo_code(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, PromoCode, item_id, "Promo code"))
    return Response(status_code=204)


@router.post("/orders/", response_model=schema.OrderOut, status_code=201, tags=["Orders"])
@router.post("/orders/guest-checkout", response_model=schema.OrderOut, status_code=201, tags=["Orders"])
def create_order(request: schema.CheckoutCreate, db: Session = Depends(get_db)):
    return _create_order(db, request)


@router.get("/orders/", response_model=list[schema.OrderOut], tags=["Orders"])
def list_orders(
    start_date: date | None = None,
    end_date: date | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    query = db.query(Order).options(selectinload(Order.items)).order_by(Order.id)
    query = _date_range(query, start_date, end_date, Order.created_at)
    if status_filter is not None:
        if status_filter not in ORDER_STATUSES:
            raise HTTPException(status_code=422, detail="Invalid order status")
        query = query.filter(Order.status == status_filter)
    return query.all()


@router.get("/orders/track/{tracking_number}", response_model=schema.OrderOut, tags=["Orders"])
def track_order(tracking_number: str, db: Session = Depends(get_db)):
    order = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.tracking_number == tracking_number)
        .first()
    )
    if order is None:
        _not_found("Order")
    return order


@router.get("/orders/{item_id}", response_model=schema.OrderOut, tags=["Orders"])
def get_order(item_id: int, db: Session = Depends(get_db)):
    order = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.id == item_id)
        .first()
    )
    if order is None:
        _not_found("Order")
    return order


@router.put("/orders/{item_id}", response_model=schema.OrderOut, tags=["Orders"])
def update_order(item_id: int, request: schema.OrderUpdate, db: Session = Depends(get_db)):
    order = _get_or_404(db, Order, item_id, "Order")
    changes = request.model_dump(exclude_unset=True)
    order_type = changes.get("order_type", order.order_type)
    if "order_type" in changes and changes["order_type"] is None:
        raise HTTPException(status_code=422, detail="order_type cannot be null")
    if "items" in changes and request.items is None:
        raise HTTPException(status_code=422, detail="items cannot be null")
    address = changes.get("delivery_address", order.delivery_address)
    if order_type == "delivery" and not (address and address.strip()):
        raise HTTPException(status_code=422, detail="delivery_address is required for delivery orders")
    if order_type == "takeout":
        address = None

    try:
        if "items" in changes:
            _release_order_items(db, list(order.items))
            for existing in list(order.items):
                db.delete(existing)
            db.flush()
            lines = _reserve_items(db, request.items or [])
            order.items = lines
        if "promo_code" in changes:
            order.promo_code = _lookup_promo(db, changes["promo_code"])
        for key in ("guest_name", "guest_contact", "status"):
            if key in changes:
                value = changes[key]
                if value is None:
                    raise HTTPException(status_code=422, detail=f"{key} cannot be null")
                setattr(order, key, value.strip() if key in {"guest_name", "guest_contact"} else value)
        order.order_type = order_type
        order.delivery_address = address.strip() if address else None
        _recalculate_order(order)
        _commit(db)
    except HTTPException:
        db.rollback()
        raise
    db.refresh(order)
    return order


@router.delete("/orders/{item_id}", status_code=204, tags=["Orders"])
def delete_order(item_id: int, db: Session = Depends(get_db)):
    order = _get_or_404(db, Order, item_id, "Order")
    _release_order_items(db, list(order.items))
    _delete_record(db, order)
    return Response(status_code=204)


@router.get("/order-items/", response_model=list[schema.OrderItemOut], tags=["Orders"])
def list_order_items(order_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(OrderItem)
    if order_id is not None:
        query = query.filter(OrderItem.order_id == order_id)
    return query.order_by(OrderItem.id).all()


@router.post("/order-items/", response_model=schema.OrderItemOut, status_code=201, tags=["Orders"])
def create_order_item(request: schema.OrderItemCreate, db: Session = Depends(get_db)):
    order = _get_or_404(db, Order, request.order_id, "Order")
    try:
        lines = _reserve_items(
            db, [schema.CheckoutItem(menu_item_id=request.menu_item_id, quantity=request.quantity)]
        )
        line = lines[0]
        order.items.append(line)
        _recalculate_order(order)
        _commit(db)
    except HTTPException:
        db.rollback()
        raise
    db.refresh(line)
    return line


@router.get("/order-items/{item_id}", response_model=schema.OrderItemOut, tags=["Orders"])
def get_order_item(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, OrderItem, item_id, "Order item")


@router.put("/order-items/{item_id}", response_model=schema.OrderItemOut, tags=["Orders"])
def update_order_item(item_id: int, request: schema.OrderItemUpdate, db: Session = Depends(get_db)):
    line = _get_or_404(db, OrderItem, item_id, "Order item")
    old_order = _get_or_404(db, Order, line.order_id, "Order")
    changes = request.model_dump(exclude_unset=True)
    _reject_nulls(changes, {"order_id", "menu_item_id", "quantity"})
    target_order_id = changes.get("order_id", line.order_id)
    new_order = _get_or_404(db, Order, target_order_id, "Order")
    old_menu_id, old_quantity = line.menu_item_id, line.quantity
    _release_order_items(db, [line])
    menu_id = changes.get("menu_item_id", old_menu_id)
    quantity = changes.get("quantity", old_quantity)
    try:
        replacement = _reserve_items(
            db, [schema.CheckoutItem(menu_item_id=menu_id, quantity=quantity)]
        )[0]
        line.menu_item_id = replacement.menu_item_id
        line.quantity = replacement.quantity
        line.unit_price = replacement.unit_price
        line.order = new_order
        _recalculate_order(old_order)
        if new_order.id != old_order.id:
            _recalculate_order(new_order)
        _commit(db)
    except HTTPException:
        db.rollback()
        raise
    db.refresh(line)
    return line


@router.delete("/order-items/{item_id}", status_code=204, tags=["Orders"])
def delete_order_item(item_id: int, db: Session = Depends(get_db)):
    line = _get_or_404(db, OrderItem, item_id, "Order item")
    order = _get_or_404(db, Order, line.order_id, "Order")
    _release_order_items(db, [line])
    db.delete(line)
    _recalculate_order(order)
    _commit(db)
    return Response(status_code=204)


@router.get("/payments/", response_model=list[schema.PaymentOut], tags=["Payments"])
def list_payments(order_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Payment)
    if order_id is not None:
        query = query.filter(Payment.order_id == order_id)
    return query.order_by(Payment.id).all()


@router.post("/payments/", response_model=schema.PaymentOut, status_code=201, tags=["Payments"])
def create_payment(request: schema.PaymentCreate, db: Session = Depends(get_db)):
    order = _get_or_404(db, Order, request.order_id, "Order")
    if request.amount > order.total_amount:
        raise HTTPException(status_code=400, detail="Payment cannot exceed the order total")
    if request.status == "paid":
        paid_total = (
            db.query(func.coalesce(func.sum(Payment.amount), 0))
            .filter(Payment.order_id == order.id, Payment.status == "paid")
            .scalar()
        )
        if Decimal(paid_total or 0) + request.amount > order.total_amount:
            raise HTTPException(status_code=400, detail="Paid payments cannot exceed the order total")
    values = request.model_dump()
    if values["status"] == "paid" and values["paid_at"] is None:
        values["paid_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    record = Payment(**values)
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/payments/{item_id}", response_model=schema.PaymentOut, tags=["Payments"])
def get_payment(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, Payment, item_id, "Payment")


@router.put("/payments/{item_id}", response_model=schema.PaymentOut, tags=["Payments"])
def update_payment(item_id: int, request: schema.PaymentUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, Payment, item_id, "Payment")
    changes = request.model_dump(exclude_unset=True)
    _reject_nulls(changes, {"order_id"})
    amount = changes.get("amount", record.amount)
    order_id = changes.get("order_id", record.order_id)
    order = _get_or_404(db, Order, order_id, "Order")
    if amount > order.total_amount:
        raise HTTPException(status_code=400, detail="Payment cannot exceed the order total")
    if changes.get("status", record.status) == "paid":
        paid_total = (
            db.query(func.coalesce(func.sum(Payment.amount), 0))
            .filter(
                Payment.order_id == order.id,
                Payment.status == "paid",
                Payment.id != record.id,
            )
            .scalar()
        )
        if Decimal(paid_total or 0) + amount > order.total_amount:
            raise HTTPException(status_code=400, detail="Paid payments cannot exceed the order total")
    _apply_fields(record, request, nullable_fields={"paid_at"})
    if record.status == "paid" and record.paid_at is None:
        record.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/payments/{item_id}", status_code=204, tags=["Payments"])
def delete_payment(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, Payment, item_id, "Payment"))
    return Response(status_code=204)


@router.get("/reviews/", response_model=list[schema.ReviewOut], tags=["Reviews"])
def list_reviews(
    menu_item_id: int | None = None,
    is_complaint: bool | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Review)
    if menu_item_id is not None:
        query = query.filter(Review.menu_item_id == menu_item_id)
    if is_complaint is not None:
        query = query.filter(Review.is_complaint.is_(is_complaint))
    return query.order_by(Review.id).all()


@router.post("/reviews/", response_model=schema.ReviewOut, status_code=201, tags=["Reviews"])
def create_review(request: schema.ReviewCreate, db: Session = Depends(get_db)):
    _get_or_404(db, MenuItem, request.menu_item_id, "Menu item")
    order = _get_or_404(db, Order, request.order_id, "Order")
    if not any(item.menu_item_id == request.menu_item_id for item in order.items):
        raise HTTPException(status_code=400, detail="The ordered menu item is not in this order")
    record = Review(**request.model_dump())
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/reviews/dishes/summary", tags=["Reviews"])
def review_summary(
    low_rating_below: int = Query(default=3, ge=1, le=5), db: Session = Depends(get_db)
):
    rows = (
        db.query(
            MenuItem.id,
            MenuItem.name,
            func.count(Review.id),
            func.avg(Review.rating),
            func.sum(case((Review.is_complaint.is_(True), 1), else_=0)),
        )
        .outerjoin(Review, Review.menu_item_id == MenuItem.id)
        .group_by(MenuItem.id, MenuItem.name)
        .order_by(MenuItem.id)
        .all()
    )
    return [
        {
            "menu_item_id": item_id,
            "name": name,
            "review_count": count,
            "average_rating": float(avg) if avg is not None else None,
            "complaint_count": int(complaints or 0),
            "low_rated": avg is not None and avg < low_rating_below,
        }
        for item_id, name, count, avg, complaints in rows
    ]


@router.get("/reviews/{item_id}", response_model=schema.ReviewOut, tags=["Reviews"])
def get_review(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, Review, item_id, "Review")


@router.put("/reviews/{item_id}", response_model=schema.ReviewOut, tags=["Reviews"])
def update_review(item_id: int, request: schema.ReviewUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, Review, item_id, "Review")
    changes = request.model_dump(exclude_unset=True)
    _reject_nulls(changes, {"menu_item_id", "order_id"})
    menu_item_id = changes.get("menu_item_id", record.menu_item_id)
    order_id = changes.get("order_id", record.order_id)
    _get_or_404(db, MenuItem, menu_item_id, "Menu item")
    order = _get_or_404(db, Order, order_id, "Order")
    if not any(item.menu_item_id == menu_item_id for item in order.items):
        raise HTTPException(status_code=400, detail="The ordered menu item is not in this order")
    _apply_fields(record, request, nullable_fields={"comment"})
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/reviews/{item_id}", status_code=204, tags=["Reviews"])
def delete_review(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, Review, item_id, "Review"))
    return Response(status_code=204)


@router.get("/ingredients/alerts", response_model=list[schema.IngredientOut], tags=["Inventory"])
def ingredient_alerts(db: Session = Depends(get_db)):
    return (
        db.query(Ingredient)
        .filter(Ingredient.low_stock_alert.is_(True))
        .order_by(Ingredient.id)
        .all()
    )


@router.get("/ingredients/", response_model=list[schema.IngredientOut], tags=["Inventory"])
def list_ingredients(db: Session = Depends(get_db)):
    return db.query(Ingredient).order_by(Ingredient.id).all()


@router.post("/ingredients/", response_model=schema.IngredientOut, status_code=201, tags=["Inventory"])
def create_ingredient(request: schema.IngredientCreate, db: Session = Depends(get_db)):
    values = request.model_dump()
    values["low_stock_alert"] = values["stock_quantity"] <= values["reorder_threshold"]
    record = Ingredient(**values)
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/ingredients/{item_id}", response_model=schema.IngredientOut, tags=["Inventory"])
def get_ingredient(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, Ingredient, item_id, "Ingredient")


@router.put("/ingredients/{item_id}", response_model=schema.IngredientOut, tags=["Inventory"])
def update_ingredient(item_id: int, request: schema.IngredientUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, Ingredient, item_id, "Ingredient")
    _apply_fields(record, request)
    record.low_stock_alert = (
        Decimal(record.stock_quantity) <= Decimal(record.reorder_threshold)
    )
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/ingredients/{item_id}", status_code=204, tags=["Inventory"])
def delete_ingredient(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, Ingredient, item_id, "Ingredient"))
    return Response(status_code=204)


@router.get("/menu-item-ingredients/", response_model=list[schema.MenuItemIngredientOut], tags=["Inventory"])
def list_menu_item_ingredients(menu_item_id: int | None = None, ingredient_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(MenuItemIngredient)
    if menu_item_id is not None:
        query = query.filter(MenuItemIngredient.menu_item_id == menu_item_id)
    if ingredient_id is not None:
        query = query.filter(MenuItemIngredient.ingredient_id == ingredient_id)
    return query.order_by(MenuItemIngredient.id).all()


@router.post("/menu-item-ingredients/", response_model=schema.MenuItemIngredientOut, status_code=201, tags=["Inventory"])
def create_menu_item_ingredient(request: schema.MenuItemIngredientCreate, db: Session = Depends(get_db)):
    _get_or_404(db, MenuItem, request.menu_item_id, "Menu item")
    _get_or_404(db, Ingredient, request.ingredient_id, "Ingredient")
    record = MenuItemIngredient(**request.model_dump())
    db.add(record)
    _commit(db)
    db.refresh(record)
    return record


@router.get("/menu-item-ingredients/{item_id}", response_model=schema.MenuItemIngredientOut, tags=["Inventory"])
def get_menu_item_ingredient(item_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, MenuItemIngredient, item_id, "Menu item ingredient")


@router.put("/menu-item-ingredients/{item_id}", response_model=schema.MenuItemIngredientOut, tags=["Inventory"])
def update_menu_item_ingredient(item_id: int, request: schema.MenuItemIngredientUpdate, db: Session = Depends(get_db)):
    record = _get_or_404(db, MenuItemIngredient, item_id, "Menu item ingredient")
    changes = request.model_dump(exclude_unset=True)
    if changes.get("menu_item_id") is not None:
        _get_or_404(db, MenuItem, changes["menu_item_id"], "Menu item")
    if changes.get("ingredient_id") is not None:
        _get_or_404(db, Ingredient, changes["ingredient_id"], "Ingredient")
    _apply_fields(record, request)
    _commit(db)
    db.refresh(record)
    return record


@router.delete("/menu-item-ingredients/{item_id}", status_code=204, tags=["Inventory"])
def delete_menu_item_ingredient(item_id: int, db: Session = Depends(get_db)):
    _delete_record(db, _get_or_404(db, MenuItemIngredient, item_id, "Menu item ingredient"))
    return Response(status_code=204)


def _paid_revenue_query(db: Session):
    return db.query(func.coalesce(func.sum(Payment.amount), 0)).join(Order).filter(
        Payment.status == "paid"
    )


@router.get("/reports/revenue/daily", tags=["Reports"])
def daily_revenue(
    date_value: date | None = Query(default=None, alias="date"),
    report_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = date_value or report_date
    if target_date is None:
        raise HTTPException(status_code=422, detail="date is required")
    total = _date_range(
        _paid_revenue_query(db), target_date, target_date, Order.created_at
    ).scalar()
    return {"date": target_date.isoformat(), "revenue": str(Decimal(total or 0).quantize(CENT))}


@router.get("/reports/revenue", tags=["Reports"])
def revenue_by_range(start_date: date, end_date: date, db: Session = Depends(get_db)):
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must be on or before end_date")
    query = _paid_revenue_query(db)
    query = _date_range(query, start_date, end_date, Order.created_at)
    total = query.scalar()
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "revenue": str(Decimal(total or 0).quantize(CENT)),
    }


@router.get("/reports/orders", response_model=list[schema.OrderOut], tags=["Reports"])
def report_orders(
    start_date: date | None = None,
    end_date: date | None = None,
    order_id: int | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Order).options(selectinload(Order.items)).order_by(Order.created_at)
    query = _date_range(query, start_date, end_date, Order.created_at)
    if order_id is not None:
        query = query.filter(Order.id == order_id)
    return query.all()


@router.get("/reports/revenue/monthly/{year}", tags=["Reports"])
def monthly_revenue(year: int, db: Session = Depends(get_db)):
    if year < 1 or year > 9999:
        raise HTTPException(status_code=422, detail="year must be between 1 and 9999")
    rows = (
        _paid_revenue_query(db)
        .filter(func.extract("year", Order.created_at) == year)
        .with_entities(
            func.extract("month", Order.created_at),
            func.sum(Payment.amount),
        )
        .group_by(func.extract("month", Order.created_at))
        .order_by(func.extract("month", Order.created_at))
        .all()
    )
    totals = {int(month): str(Decimal(total or 0).quantize(CENT)) for month, total in rows}
    return {"year": year, "monthly_revenue": {month: totals.get(month, "0.00") for month in range(1, 13)}}


@router.get("/reports/revenue/yearly", tags=["Reports"])
def yearly_revenue(db: Session = Depends(get_db)):
    rows = (
        _paid_revenue_query(db)
        .with_entities(func.extract("year", Order.created_at), func.sum(Payment.amount))
        .group_by(func.extract("year", Order.created_at))
        .order_by(func.extract("year", Order.created_at))
        .all()
    )
    return {
        "yearly_revenue": {int(year): str(Decimal(total or 0).quantize(CENT)) for year, total in rows}
    }
