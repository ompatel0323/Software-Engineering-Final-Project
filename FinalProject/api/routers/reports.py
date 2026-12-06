from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..controllers import reports as controller
from ..dependencies.database import get_db
from ..schemas.reports import SalesReport

router = APIRouter(
    tags=["Sales & Revenue Reporting"], prefix="/reports"
)


@router.get("/sales", response_model=SalesReport)
def sales_report(
    start_date: date | None = None,
    end_date: date | None = None,
    period: Literal["day", "month", "year"] = "day",
    db: Session = Depends(get_db),
):
    return controller.sales_report(
        db=db, start_date=start_date, end_date=end_date, period=period
    )
