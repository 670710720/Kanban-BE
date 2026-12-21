"""GET /projects/{pid}/events (ต้องล็อกอิน) ส่วนตัดสิน/แก้/รวม event อยู่ใน cards.py"""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.event import Event
from app.models.project import Project

from app.core.database import get_db
from app.routers.auth import current_user, require
from app.services import repository

router = APIRouter(tags=["Events"], dependencies=[Depends(current_user)])


@router.get("/projects/{project_id}/events")
def read_project_events(project_id: str, db: Session = Depends(get_db)):
    p = repository.get_project(db, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return p["events"]


@router.get("/events/export", dependencies=[Depends(require("board_manager", "executive"))])
def export_event_log(project_id: str | None = None, db: Session = Depends(get_db)):
    """ดึง event log ทั้งหมด (หรือเฉพาะ ?project_id=) เป็นไฟล์ event-log.jsonl บรรทัดละ 1 event
    ไม่รวมโครงการที่ลบแล้ว ส่ง event ครบทุกบรรทัด รวมบรรทัดที่ถูก supersedes และรายการรอยืนยัน"""
    q = (select(Event.payload).join(Project, Project.project_id == Event.project_id)
         .where(Project.deleted_at.is_(None)).order_by(Event.project_id, Event.created_at, Event.event_id))
    if project_id:
        q = q.where(Event.project_id == project_id)
    lines = [json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in db.scalars(q)]
    return Response("\n".join(lines) + ("\n" if lines else ""), media_type="application/x-ndjson",
                    headers={"Content-Disposition": 'attachment; filename="event-log.jsonl"'})
