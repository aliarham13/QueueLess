from datetime import date
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy.orm import Session

from app.api.routes import token
from app.api.dependencies import get_current_business
from app.db.database import get_db
from app.db.models.business import Business
from app.schemas.queue import (
    EndQueueRequest,
    PublicQueueResponse,
    QueueScheduleCreateRequest,
    QueueScheduleResponse,
    QueueScheduleUpdateRequest,
    QueueSessionResponse,
    QueueSessionUpdateRequest,
    QueueTemplateCreateRequest,
    QueueTemplateResponse,
    QueueTemplateUpdateRequest,
    SessionQueueResponse,
    SessionQueueUpdateRequest,
)
from app.services.queue import (
    InvalidQueueDataError,
    QueueNotFoundError,
    QueueStateError,
    activate_queue_schedule,
    activate_queue_template,
    cancel_queue_session,
    cancel_session_queue,
    complete_queue_session,
    complete_session_queue,
    create_queue_schedule,
    create_queue_template,
    deactivate_queue_schedule,
    deactivate_queue_template,
    end_queue_session,
    end_session_queue,
    generate_queue_session,
    get_public_queue,
    get_queue_schedule,
    get_queue_session,
    get_queue_template,
    get_session_queue,
    list_queue_schedules,
    list_queue_sessions,
    list_queue_templates,
    list_session_queues,
    pause_queue_session,
    pause_session_queue,
    resume_queue_session,
    resume_session_queue,
    revoke_queue_schedule,
    revoke_queue_template,
    start_queue_session,
    start_session_queue,
    update_queue_schedule,
    update_queue_session,
    update_queue_template,
    update_session_queue,
)


router = APIRouter()


def _handle_queue_error(error: Exception) -> None:
    if isinstance(error, QueueNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    if isinstance(error, InvalidQueueDataError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    if isinstance(error, QueueStateError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    raise error


# -------------------------------------------------------------------
# Public queue
# -------------------------------------------------------------------


@router.get(
    "/public/{template_id}",
    response_model=PublicQueueResponse,
)
def get_public_queue_endpoint(
    template_id: UUID,
    db: Session = Depends(get_db),
):
    try:
        return get_public_queue(
            db=db,
            template_id=template_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Queue schedules
# -------------------------------------------------------------------


@router.post(
    "/schedules",
    response_model=QueueScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_queue_schedule_endpoint(
    schedule_data: QueueScheduleCreateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return create_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_data=schedule_data.model_dump(),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.get(
    "/schedules",
    response_model=list[QueueScheduleResponse],
)
def list_queue_schedules_endpoint(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    return list_queue_schedules(
        db=db,
        business_id=business.id,
    )


@router.get(
    "/schedules/{schedule_id}",
    response_model=QueueScheduleResponse,
)
def get_queue_schedule_endpoint(
    schedule_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return get_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.patch(
    "/schedules/{schedule_id}",
    response_model=QueueScheduleResponse,
)
def update_queue_schedule_endpoint(
    schedule_id: UUID,
    schedule_data: QueueScheduleUpdateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return update_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
            schedule_data=schedule_data.model_dump(
                exclude_unset=True,
            ),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/schedules/{schedule_id}/deactivate",
    response_model=QueueScheduleResponse,
)
def deactivate_queue_schedule_endpoint(
    schedule_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return deactivate_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/schedules/{schedule_id}/activate",
    response_model=QueueScheduleResponse,
)
def activate_queue_schedule_endpoint(
    schedule_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return activate_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/schedules/{schedule_id}/revoke",
    response_model=QueueScheduleResponse,
)
def revoke_queue_schedule_endpoint(
    schedule_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return revoke_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Queue templates
# -------------------------------------------------------------------


@router.post(
    "/schedules/{schedule_id}/templates",
    response_model=QueueTemplateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_queue_template_endpoint(
    schedule_id: UUID,
    template_data: QueueTemplateCreateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return create_queue_template(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
            template_data=template_data.model_dump(),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.get(
    "/schedules/{schedule_id}/templates",
    response_model=list[QueueTemplateResponse],
)
def list_queue_templates_endpoint(
    schedule_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return list_queue_templates(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.get(
    "/templates/{template_id}",
    response_model=QueueTemplateResponse,
)
def get_queue_template_endpoint(
    template_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return get_queue_template(
            db=db,
            business_id=business.id,
            template_id=template_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.patch(
    "/templates/{template_id}",
    response_model=QueueTemplateResponse,
)
def update_queue_template_endpoint(
    template_id: UUID,
    template_data: QueueTemplateUpdateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return update_queue_template(
            db=db,
            business_id=business.id,
            template_id=template_id,
            template_data=template_data.model_dump(
                exclude_unset=True,
            ),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/templates/{template_id}/deactivate",
    response_model=QueueTemplateResponse,
)
def deactivate_queue_template_endpoint(
    template_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return deactivate_queue_template(
            db=db,
            business_id=business.id,
            template_id=template_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/templates/{template_id}/activate",
    response_model=QueueTemplateResponse,
)
def activate_queue_template_endpoint(
    template_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return activate_queue_template(
            db=db,
            business_id=business.id,
            template_id=template_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/templates/{template_id}/revoke",
    response_model=QueueTemplateResponse,
)
def revoke_queue_template_endpoint(
    template_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return revoke_queue_template(
            db=db,
            business_id=business.id,
            template_id=template_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Queue sessions
# -------------------------------------------------------------------


@router.post(
    "/schedules/{schedule_id}/sessions/generate",
    response_model=QueueSessionResponse,
)
def generate_queue_session_endpoint(
    schedule_id: UUID,
    session_date: date = Query(...),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        queue_session = generate_queue_session(
            db=db,
            business_id=business.id,
            schedule_id=schedule_id,
            session_date=session_date,
        )

        if queue_session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No queue session can be generated for this date.",
            )

        return queue_session

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.get(
    "/sessions",
    response_model=list[QueueSessionResponse],
)
def list_queue_sessions_endpoint(
    schedule_id: UUID | None = Query(default=None),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    return list_queue_sessions(
        db=db,
        business_id=business.id,
        schedule_id=schedule_id,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=QueueSessionResponse,
)
def get_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return get_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.patch(
    "/sessions/{session_id}",
    response_model=QueueSessionResponse,
)
def update_queue_session_endpoint(
    session_id: UUID,
    session_data: QueueSessionUpdateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return update_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
            session_data=session_data.model_dump(
                exclude_unset=True,
            ),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.get(
    "/sessions/{session_id}/queues",
    response_model=list[SessionQueueResponse],
)
def list_session_queues_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return list_session_queues(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Individual session queues
# -------------------------------------------------------------------


@router.get(
    "/session-queues/{session_queue_id}",
    response_model=SessionQueueResponse,
)
def get_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return get_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except QueueNotFoundError as error:
        _handle_queue_error(error)


@router.patch(
    "/session-queues/{session_queue_id}",
    response_model=SessionQueueResponse,
)
def update_session_queue_endpoint(
    session_queue_id: UUID,
    queue_data: SessionQueueUpdateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return update_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            queue_data=queue_data.model_dump(
                exclude_unset=True,
            ),
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Queue session lifecycle
# -------------------------------------------------------------------


@router.post(
    "/sessions/{session_id}/start",
    response_model=QueueSessionResponse,
)
def start_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return start_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/sessions/{session_id}/pause",
    response_model=QueueSessionResponse,
)
def pause_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return pause_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/sessions/{session_id}/resume",
    response_model=QueueSessionResponse,
)
def resume_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return resume_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/sessions/{session_id}/complete",
    response_model=QueueSessionResponse,
)
def complete_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return complete_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/sessions/{session_id}/end",
    response_model=QueueSessionResponse,
)
def end_queue_session_endpoint(
    session_id: UUID,
    end_data: EndQueueRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return end_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
            reason=end_data.reason,
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/sessions/{session_id}/cancel",
    response_model=QueueSessionResponse,
)
def cancel_queue_session_endpoint(
    session_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return cancel_queue_session(
            db=db,
            business_id=business.id,
            session_id=session_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


# -------------------------------------------------------------------
# Individual session queue lifecycle
# -------------------------------------------------------------------


@router.post(
    "/session-queues/{session_queue_id}/start",
    response_model=SessionQueueResponse,
)
def start_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return start_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/session-queues/{session_queue_id}/pause",
    response_model=SessionQueueResponse,
)
def pause_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return pause_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/session-queues/{session_queue_id}/resume",
    response_model=SessionQueueResponse,
)
def resume_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return resume_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/session-queues/{session_queue_id}/complete",
    response_model=SessionQueueResponse,
)
def complete_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return complete_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/session-queues/{session_queue_id}/end",
    response_model=SessionQueueResponse,
)
def end_session_queue_endpoint(
    session_queue_id: UUID,
    end_data: EndQueueRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return end_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            reason=end_data.reason,
        )

    except (
        QueueNotFoundError,
        InvalidQueueDataError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


@router.post(
    "/session-queues/{session_queue_id}/cancel",
    response_model=SessionQueueResponse,
)
def cancel_session_queue_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return cancel_session_queue(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        QueueNotFoundError,
        QueueStateError,
    ) as error:
        _handle_queue_error(error)


router.include_router(token.router)