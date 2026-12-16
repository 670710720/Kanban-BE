"""GET /projects, GET /projects/{pid}/metrics, GET /portfolio  (ต้องล็อกอินทุกตัว, อ่านจากฐานข้อมูล)"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.routers.auth import current_user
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
    return [{"project_id": p["project_id"], "name": p["name"], "boards": p["boards"]}
            for p in repository.list_projects(db)]


@router.get("/projects/{project_id}/metrics")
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
