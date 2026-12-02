from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_business
from app.db.database import get_db
from app.db.models.business import Business
from app.schemas.audit import AuditLogListResponse
from app.services.audit import get_audit_logs


router = APIRouter()


@router.get(
    "/",
    response_model=AuditLogListResponse,
)
def list_audit_logs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=100),
    entity_type: str | None = Query(default=None, max_length=50),
    entity_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    if (
        start_date is not None
        and start_date.tzinfo is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must include a timezone.",
        )

    if (
        end_date is not None
        and end_date.tzinfo is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="end_date must include a timezone.",
        )

    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date cannot be later than end_date.",
        )

    return get_audit_logs(
        db=db,
        business_id=business.id,
        limit=limit,
        offset=offset,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        start_date=start_date,
        end_date=end_date,
    )