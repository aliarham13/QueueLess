from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_business,
    get_current_user,
)
from app.db.database import get_db
from app.db.models.business import Business
from app.db.models.user import User
from app.schemas.business import (
    BusinessCreateRequest,
    BusinessResponse,
    BusinessUpdateRequest,
)
from app.services.business import (
    BusinessAlreadyExistsError,
    InvalidBusinessDataError,
    create_business,
    update_business,
)


router = APIRouter()


@router.post(
    "/",
    response_model=BusinessResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_business_endpoint(
    business_data: BusinessCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    try:
        return create_business(
            db=db,
            owner_id=current_user.id,
            business_data=business_data.model_dump(),
        )

    except BusinessAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    except InvalidBusinessDataError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error


@router.get(
    "/me",
    response_model=BusinessResponse,
)
def get_my_business(
    business: Business = Depends(get_current_business),
):
    return business


@router.patch(
    "/me",
    response_model=BusinessResponse,
)
def update_my_business(
    business_data: BusinessUpdateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):

    try:
        return update_business(
            db=db,
            business=business,
            business_data=business_data.model_dump(
                exclude_unset=True
            ),
        )

    except InvalidBusinessDataError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error