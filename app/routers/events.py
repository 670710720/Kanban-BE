"""GET /projects/{pid}/events (ต้องล็อกอิน) ส่วนตัดสิน/แก้/รวม event อยู่ใน cards.py"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.routers.auth import current_user
from app.services import repository

router = APIRouter(tags=["Events"], dependencies=[Depends(current_user)])


@router.get("/projects/{project_id}/events")
def read_project_events(project_id: str, db: Session = Depends(get_db)):
    p = repository.get_project(db, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return p["events"]
