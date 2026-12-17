"""ชั้นกลางระหว่างฐานข้อมูลกับกฎ/สูตรที่ทำงานกับ dict (board_rules.py, metrics_service.py)

โครงสร้าง dict ของโครงการเหมือน mockData.json เดิม:
    {project_id, name, boards:[{board_id, name, columns:[{column_id,name,role}]}],
     board_state, snapshots:[{snapshot_id, taken_at, status}], events:[payload...]}

วิธีใช้ใน router:
    project = repository.get_project(db, project_id, for_update=True)   # ล็อกแถวถ้าจะแก้
    board_rules.decide(project, event_id, "reject", user)                # แก้ dict
    repository.save_project(db, project)                                 # เขียนกลับ + commit
สมมติว่า 1 โครงการมี 1 กระดาน (ตามข้อมูลจำลอง) ใช้กระดานแรกเป็นกระดานหลัก
"""
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Board, BoardColumn, BoardMemory, Event, Project, Snapshot


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _build(db: Session, proj: Project, for_update: bool) -> dict:
    q = select(Board).where(Board.project_id == proj.project_id).order_by(Board.board_id)
    if for_update:
        q = q.with_for_update()
    boards = db.scalars(q).all()
    cols = db.scalars(
        select(BoardColumn)
        .where(BoardColumn.board_id.in_([b.board_id for b in boards]))
        .order_by(BoardColumn.board_id, BoardColumn.position)
    ).all() if boards else []
    snaps = db.scalars(
        select(Snapshot).where(Snapshot.project_id == proj.project_id).order_by(Snapshot.taken_at, Snapshot.snapshot_id)
    ).all()
    events = db.scalars(
        select(Event).where(Event.project_id == proj.project_id).order_by(Event.created_at, Event.event_id)
    ).all()
    return {
        "project_id": proj.project_id,
        "name": proj.name,
        "due_date": proj.due_date.isoformat() if proj.due_date else None,
        "completed_at": _iso(proj.completed_at) if proj.completed_at else None,
        "boards": [
            {"board_id": b.board_id, "name": b.name,
             "columns": [{"column_id": c.column_id, "name": c.name, "role": c.role}
                         for c in cols if c.board_id == b.board_id]}
            for b in boards
        ],
        "board_state": deepcopy(boards[0].state) if boards else {},
        "snapshots": [{"snapshot_id": s.snapshot_id, "taken_at": _iso(s.taken_at), "status": s.status} for s in snaps],
        "events": [deepcopy(e.payload) for e in events],
    }


def list_projects(db: Session) -> list[dict]:
    q = select(Project).where(Project.deleted_at.is_(None)).order_by(Project.project_id)
    return [_build(db, p, False) for p in db.scalars(q).all()]


def get_project(db: Session, project_id: str, for_update: bool = False) -> dict | None:
    proj = db.get(Project, project_id)
    if proj is None or proj.deleted_at is not None:
        return None
    if for_update:
        db.refresh(proj, with_for_update=True)  # ล็อกแถวโครงการด้วย กันกดปิดโครงการพร้อมกับแก้กระดาน
    return _build(db, proj, for_update)


def get_project_of_event(db: Session, event_id: str, for_update: bool = False) -> dict | None:
    ev = db.get(Event, event_id)
    return get_project(db, ev.project_id, for_update) if ev else None


def save_project(db: Session, project: dict) -> None:
    """เขียนสิ่งที่เปลี่ยนใน dict กลับลง DB แล้ว commit: สถานะกระดาน, event ใหม่, snapshot ใหม่
    event เดิมไม่ถูกแก้ (log เพิ่มบรรทัดอย่างเดียว) ถ้าเกิดข้อผิดพลาดจะ rollback ทั้งหมด"""
    try:
        pid = project["project_id"]
        board = db.get(Board, project["board_state"]["board_id"]) if project.get("board_state") else None
        if board is not None:
            board.state = deepcopy(project["board_state"])  # ต้องกำหนดทั้งก้อน ไม่งั้น SQLAlchemy ไม่รู้ว่าเปลี่ยน

        have = set(db.scalars(select(Event.event_id).where(Event.project_id == pid)).all())
        for e in project["events"]:
            if e["event_id"] not in have:
                db.add(Event(event_id=e["event_id"], project_id=pid, payload=deepcopy(e),
                             created_at=_parse(e.get("recorded_at") or datetime.now(timezone.utc).isoformat())))

        have_s = {r.snapshot_id: r for r in db.scalars(select(Snapshot).where(Snapshot.project_id == pid)).all()}
        bid = project["boards"][0]["board_id"]
        for s in project["snapshots"]:
            row = have_s.get(s["snapshot_id"])
            if row is None:
                db.add(Snapshot(snapshot_id=s["snapshot_id"], project_id=pid, board_id=bid,
                                taken_at=_parse(s["taken_at"]), status=s["status"]))
            elif row.status != s["status"]:
                row.status = s["status"]  # เช่น processing -> processed / failed
        db.commit()
    except Exception:
        db.rollback()
        raise


# ---------- จัดการตัวโครงการ ----------
DEFAULT_COLUMNS = [
    ("col-backlog", "Backlog", "waiting"), ("col-todo", "To Do", "waiting"),
    ("col-doing", "Doing", "active"), ("col-review", "Review", "active"), ("col-done", "Done", "done"),
]


def name_taken(db: Session, name: str, except_id: str | None = None) -> bool:
    q = select(Project.project_id).where(Project.name == name, Project.deleted_at.is_(None))
    return any(pid != except_id for pid in db.scalars(q).all())


def create_project(db: Session, name: str, due_date: str | None) -> str:
    """สร้างโครงการ + กระดาน 1 ใบ (5 คอลัมน์มาตรฐาน) ที่ยังว่าง"""
    from datetime import date
    pid = f"prj-{int(datetime.now(timezone.utc).timestamp() * 1000)}"
    bid = f"board-{pid}"
    try:
        db.add(Project(project_id=pid, name=name, due_date=date.fromisoformat(due_date) if due_date else None))
        db.flush()  # ให้ projects ถูกสร้างก่อน boards (มี foreign key)
        db.add(Board(board_id=bid, project_id=pid, name=f"กระดาน {name}",
                     state={"schema_version": "1.0", "project_id": pid, "board_id": bid, "as_of_snapshot_id": None,
                            "as_of_captured_at": None, "recent_snapshots": [], "cards": []}))
        db.flush()
        for i, (cid, cname, role) in enumerate(DEFAULT_COLUMNS):
            db.add(BoardColumn(board_id=bid, column_id=cid, name=cname, role=role, position=i))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return pid


def update_project(db: Session, project_id: str, **values) -> bool:
    """values: name, due_date (ISO หรือ None), completed_at, deleted_at"""
    from datetime import date
    proj = db.get(Project, project_id)
    if proj is None or proj.deleted_at is not None:
        db.rollback()
        return False
    if "name" in values and values["name"] is not None:
        proj.name = values["name"]
    if "due_date" in values:
        d = values["due_date"]
        proj.due_date = date.fromisoformat(d) if d else None
    for k in ("completed_at", "deleted_at"):
        if k in values:
            setattr(proj, k, values[k])
    db.commit()
    return True


# ---------- ความจำของงาน 2 ----------
def load_memory(db: Session, board_id: str) -> dict | None:
    row = db.get(BoardMemory, board_id)
    return deepcopy(row.memory) if row else None


def stage_memory(db: Session, board_id: str, memory: dict) -> None:
    """เตรียมบันทึกความจำ (ยังไม่ commit) ให้ commit พร้อมกับ save_project ในธุรกรรมเดียวกัน"""
    row = db.get(BoardMemory, board_id)
    if row is None:
        db.add(BoardMemory(board_id=board_id, memory=deepcopy(memory)))
    else:
        row.memory = deepcopy(memory)
