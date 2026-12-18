"""GET /projects, GET /projects/{pid}/metrics, GET /portfolio  (ต้องล็อกอินทุกตัว, อ่านจากฐานข้อมูล)"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.routers.auth import current_user, require
from app.services import repository
from app.services.metrics_service import compute_metrics, health_summary

router = APIRouter(tags=["Projects"], dependencies=[Depends(current_user)])


def as_of_date() -> str:
    return settings.as_of_date or datetime.now(timezone(timedelta(hours=7))).date().isoformat()


def _columns(project: dict) -> list[dict]:
    return project["boards"][0]["columns"]


def _metrics(project: dict) -> dict:
    return compute_metrics(project["events"], _columns(project), as_of_date(), project["board_state"])


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)):
    return [{"project_id": p["project_id"], "name": p["name"], "due_date": p["due_date"],
             "completed_at": p["completed_at"], "boards": p["boards"]}
            for p in repository.list_projects(db)]


class NewProject(BaseModel):
    name: str
    due_date: str | None = None


class EditProject(BaseModel):
    name: str | None = None
    due_date: str | None = None


def _clean(name: str | None) -> str | None:
    name = (name or "").strip()
    return name or None


def _check_date(d: str | None):
    if d:
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid_request")


def _now():
    return datetime.now(timezone.utc)


@router.post("/projects", dependencies=[Depends(require("board_manager"))])
def create_project(body: NewProject, db: Session = Depends(get_db)):
    name = _clean(body.name)
    if name is None:
        raise HTTPException(status_code=422, detail="invalid_request")
    _check_date(body.due_date)
    if repository.name_taken(db, name):
        raise HTTPException(status_code=409, detail="duplicate_name")
    return {"project_id": repository.create_project(db, name, body.due_date), "name": name}


@router.patch("/projects/{project_id}", dependencies=[Depends(require("board_manager"))])
def edit_project(project_id: str, body: EditProject, db: Session = Depends(get_db)):
    name = _clean(body.name)
    if body.name is not None and name is None:
        raise HTTPException(status_code=422, detail="invalid_request")
    _check_date(body.due_date)
    if name and repository.name_taken(db, name, except_id=project_id):
        raise HTTPException(status_code=409, detail="duplicate_name")
    values = {"due_date": body.due_date}
    if name:
        values["name"] = name
    if not repository.update_project(db, project_id, **values):
        raise HTTPException(status_code=404, detail="project_not_found")
    return {"ok": True}


@router.delete("/projects/{project_id}", dependencies=[Depends(require("board_manager"))])
def delete_project(project_id: str, db: Session = Depends(get_db)):
    # ซ่อนแทนการลบจริง เพราะ event log ใช้ในงานวิจัย
    if not repository.update_project(db, project_id, deleted_at=_now()):
        raise HTTPException(status_code=404, detail="project_not_found")
    return {"ok": True}


@router.post("/projects/{project_id}/complete", dependencies=[Depends(require("executive"))])
def complete_project(project_id: str, db: Session = Depends(get_db)):
    if not repository.update_project(db, project_id, completed_at=_now()):
        raise HTTPException(status_code=404, detail="project_not_found")
    return {"ok": True}


@router.post("/projects/{project_id}/reopen", dependencies=[Depends(require("executive"))])
def reopen_project(project_id: str, db: Session = Depends(get_db)):
    if not repository.update_project(db, project_id, completed_at=None):
        raise HTTPException(status_code=404, detail="project_not_found")
    return {"ok": True}


@router.get("/projects/{project_id}/metrics", dependencies=[Depends(require("executive"))])
def project_metrics(project_id: str, db: Session = Depends(get_db)):
    p = repository.get_project(db, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return _metrics(p)


@router.get("/portfolio")
def portfolio(db: Session = Depends(get_db)):
    as_of = as_of_date()
    rows = []
    for p in repository.list_projects(db):
        m = _metrics(p)
        names = {c["column_id"]: c.get("name", c["column_id"]) for c in _columns(p)}
        rows.append({
            "project_id": p["project_id"], "name": p["name"], **health_summary(p, as_of),
            "wip": m["wip_total"],
            "wip_by_column": [{**w, "name": names.get(w["column_id"], w["column_id"])} for w in m["wip_by_column"]],
            "done_total": m["done_total"], "done_last_7d": m["throughput_per_week"],
            "throughput_weekly": [w["count"] for w in m["throughput_weekly"]],
            "stuck_count": len(m["stuck"]),
        })
    weeks = len(rows[0]["throughput_weekly"]) if rows else 0
    total = [sum(r["throughput_weekly"][i] for r in rows) for i in range(weeks)]
    return {"as_of_date": as_of, "projects": rows, "throughput_weekly_total": total}
