from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..controllers import inventory as controller
from ..dependencies.database import get_db
from ..schemas import inventory_alerts as alert_schema
from ..schemas import resources as schema

router = APIRouter(
    tags=["Ingredient Inventory & Alerts"], prefix="/resources"
)


@router.post("/", response_model=schema.Resource, status_code=status.HTTP_201_CREATED)
def create(request: schema.ResourceCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Resource])
def read_all(db: Session = Depends(get_db)):
    return controller.read_all(db)


@router.get("/alerts", response_model=list[schema.Resource])
def read_alerts(db: Session = Depends(get_db)):
    return controller.read_alerts(db)


@router.get(
    "/shortage-alerts", response_model=list[alert_schema.InventoryShortageAlertResponse]
)
def read_shortage_alerts(
    unacknowledged_only: bool = False, db: Session = Depends(get_db)
):
    return controller.read_shortage_alerts(
        db=db, unacknowledged_only=unacknowledged_only
    )


@router.patch(
    "/shortage-alerts/{alert_id}",
    response_model=alert_schema.InventoryShortageAlertResponse,
)
def acknowledge_shortage_alert(
    alert_id: int,
    request: alert_schema.InventoryShortageAlertUpdate,
    db: Session = Depends(get_db),
):
    return controller.acknowledge_shortage_alert(
        db=db, alert_id=alert_id, request=request
    )


@router.get("/{item_id}", response_model=schema.Resource)
def read_one(item_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db=db, item_id=item_id)


@router.put("/{item_id}", response_model=schema.Resource)
@router.patch("/{item_id}", response_model=schema.Resource)
def update(item_id: int, request: schema.ResourceUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, item_id=item_id, request=request)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete(item_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, item_id=item_id)
