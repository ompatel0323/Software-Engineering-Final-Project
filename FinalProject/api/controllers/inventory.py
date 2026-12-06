from collections import defaultdict

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.inventory_alerts import InventoryShortageAlert
from ..models.recipes import Recipe
from ..models.resources import Resource
from ..schemas.inventory_alerts import InventoryShortageAlertUpdate
from ..schemas.resources import ResourceCreate, ResourceUpdate


def _resource_requirements(db: Session, quantities: dict[int, int]) -> dict[int, int]:
    if not quantities:
        return {}
    recipes = db.scalars(
        select(Recipe).where(Recipe.menu_item_id.in_(quantities))
    ).all()
    required: dict[int, int] = defaultdict(int)
    for recipe in recipes:
        required[recipe.resource_id] += recipe.amount_required * quantities[recipe.menu_item_id]
    return dict(required)


def adjust_inventory(
    db: Session,
    previous_quantities: dict[int, int],
    updated_quantities: dict[int, int],
) -> None:
    previous_requirements = _resource_requirements(db, previous_quantities)
    updated_requirements = _resource_requirements(db, updated_quantities)
    deltas = {
        resource_id: updated_requirements.get(resource_id, 0)
        - previous_requirements.get(resource_id, 0)
        for resource_id in previous_requirements.keys() | updated_requirements.keys()
    }
    deltas = {resource_id: delta for resource_id, delta in deltas.items() if delta}
    if not deltas:
        return

    resources = db.scalars(
        select(Resource).where(Resource.id.in_(deltas)).with_for_update()
    ).all()
    resources_by_id = {resource.id: resource for resource in resources}
    shortages = []
    for resource_id, delta in deltas.items():
        resource = resources_by_id.get(resource_id)
        if resource is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Inventory resource {resource_id} is unavailable",
            )
        if delta > 0 and resource.amount < delta:
            shortages.append((resource, delta))

    if shortages:
        db.add_all(
            InventoryShortageAlert(
                ingredient=resource.item,
                required_amount=required,
                available_amount=resource.amount,
                unit=resource.unit,
            )
            for resource, required in shortages
        )
        db.commit()
        resource, required = shortages[0]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Insufficient {resource.item}: {resource.amount} {resource.unit} "
                f"available, {required} required"
            ),
        )

    for resource_id, delta in deltas.items():
        resources_by_id[resource_id].amount -= delta


def read_shortage_alerts(
    db: Session, unacknowledged_only: bool = False
) -> list[InventoryShortageAlert]:
    query = select(InventoryShortageAlert).order_by(
        InventoryShortageAlert.created_at.desc(), InventoryShortageAlert.id.desc()
    )
    if unacknowledged_only:
        query = query.where(InventoryShortageAlert.acknowledged.is_(False))
    return db.scalars(query).all()


def acknowledge_shortage_alert(
    db: Session, alert_id: int, request: InventoryShortageAlertUpdate
) -> InventoryShortageAlert:
    alert = db.get(InventoryShortageAlert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    alert.acknowledged = request.acknowledged
    try:
        db.commit()
        db.refresh(alert)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return alert


def create(db: Session, request: ResourceCreate):
    resource = Resource(**request.model_dump())
    try:
        db.add(resource)
        db.commit()
        db.refresh(resource)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return resource


def read_all(db: Session):
    return db.scalars(select(Resource).order_by(Resource.id)).all()


def read_alerts(db: Session):
    return db.scalars(
        select(Resource)
        .where(Resource.amount <= Resource.low_stock_threshold)
        .order_by(Resource.amount, Resource.item)
    ).all()


def read_one(db: Session, item_id: int):
    resource = db.get(Resource, item_id)
    if resource is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    return resource


def update(db: Session, item_id: int, request: ResourceUpdate):
    resource = read_one(db, item_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(resource, field, value)
    try:
        db.commit()
        db.refresh(resource)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return resource


def delete(db: Session, item_id: int):
    resource = read_one(db, item_id)
    try:
        db.delete(resource)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(getattr(error, "orig", error)),
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
