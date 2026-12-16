"""GET /projects/{pid}/events (ต้องล็อกอิน) ส่วนตัดสิน/แก้/รวม event ย้ายไป cards.py แล้ว"""
from fastapi import APIRouter, Depends, HTTPException

from app.routers.auth import current_user
from app.services.mock_data_service import NotFoundError, list_project_events

router = APIRouter(tags=["Events"], dependencies=[Depends(current_user)])


@router.get("/projects/{project_id}/events")
def read_project_events(project_id: str):
    try:
        return list_project_events(project_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
