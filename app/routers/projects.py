"""GET /projects, GET /projects/{pid}/metrics, GET /portfolio  (ต้องล็อกอินทุกตัว)"""
from fastapi import APIRouter, Depends, HTTPException

from app.routers.auth import current_user
from app.services.metrics_service import compute_metrics, effective_events
from app.services.mock_data_service import data, find_project

router = APIRouter(tags=["Projects"], dependencies=[Depends(current_user)])


def _as_of() -> str:
    # โหมดทดลอง: ใช้วันที่ที่ mockData กำหนด; ของจริงให้เปลี่ยนเป็นวันที่ของภาพล่าสุด
    return data["generated_for_date"]


def _columns(project: dict) -> list[dict]:
    return project["boards"][0]["columns"]


def _metrics(project: dict) -> dict:
    return compute_metrics(project.get("events", []), _columns(project), _as_of(), project.get("board_state"))


@router.get("/projects")
def list_projects():
    return [{"project_id": p["project_id"], "name": p["name"], "boards": p["boards"]} for p in data["projects"]]


@router.get("/projects/{project_id}/metrics")
def project_metrics(project_id: str):
    p = find_project(project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return _metrics(p)


@router.get("/portfolio")
def portfolio():
    rows = []
    for p in data["projects"]:
        m = _metrics(p)
        names = {c["column_id"]: c.get("name", c["column_id"]) for c in _columns(p)}
        pending = sum(1 for e in effective_events(p.get("events", [])) if e.get("status") == "proposed")
        rows.append({
            "project_id": p["project_id"], "name": p["name"], **p.get("summary", {}),
            "pending_review_count": pending, "wip": m["wip_total"],
            "wip_by_column": [{**w, "name": names.get(w["column_id"], w["column_id"])} for w in m["wip_by_column"]], "done_total": m["done_total"],
            "done_last_7d": m["throughput_per_week"],
            "throughput_weekly": [w["count"] for w in m["throughput_weekly"]],
            "stuck_count": len(m["stuck"]),
        })
    weeks = len(rows[0]["throughput_weekly"]) if rows else 0
    total = [sum(r["throughput_weekly"][i] for r in rows) for i in range(weeks)]
    return {"as_of_date": _as_of(), "projects": rows, "throughput_weekly_total": total}
