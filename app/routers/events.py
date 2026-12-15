
from fastapi import APIRouter, HTTPException

from app.schemas.events import (
    EventDecisionRequest,
    EventDecisionResponse,
)

from app.services.mock_data_service import (
    ConflictError,
    NotFoundError,
    decide_event,
    list_project_events,
)

router = APIRouter(tags=["Events"])


@router.get("/projects/{project_id}/events")
def read_project_events(project_id: str):
    try:
        return list_project_events(project_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post(
    "/events/{event_id}/decision",
    response_model=EventDecisionResponse
)
def review_event(event_id: str, body: EventDecisionRequest):
    try:
        return decide_event(
            event_id,
            body.decision,
            body.reviewer
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
