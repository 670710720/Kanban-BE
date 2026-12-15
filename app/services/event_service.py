from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.board import Board
from app.models.event import Event

class NotFoundError(Exception):
    pass

class ConflictError(Exception):
    pass

def list_project_events(db: Session, project_id: str) -> list[dict]:
    rows = db.scalars(
        select(Event).where(Event.project_id == project_id).order_by(Event.created_at, Event.event_id)
    ).all()
    return [row.payload for row in rows]

def decide_event(db: Session, event_id: str, decision: str, reviewer: str) -> dict:
    # Lock แถว Event เดิมระหว่างตัดสินใจ ป้องกันการ review ซ้ำพร้อมกัน
    old_row = db.scalar(select(Event).where(Event.event_id == event_id).with_for_update())
    if old_row is None:
        raise NotFoundError("unknown_event")

    old = deepcopy(old_row.payload)

    # Event ที่ถูก supersede แล้วไม่ควรถูกตัดสินซ้ำ
    already_superseded = db.scalar(
        select(Event.event_id).where(Event.payload["supersedes"].as_string() == event_id).limit(1)
    )
    if already_superseded:
        raise ConflictError("event_already_reviewed")

    new_id = f"{event_id}-review-{uuid4().hex[:8]}"
    status = "applied" if decision == "confirm" else "rejected"
    reviewed_at = datetime.now(timezone.utc).isoformat()

    new_event = {
        **old,
        "event_id": new_id,
        "status": status,
        "supersedes": event_id,
        "decision": {
            "source": "human_confirmed" if decision == "confirm" else "human_rejected",
            "reviewer": reviewer,
            "reviewed_at": reviewed_at,
        },
    }

    # เมื่อปฏิเสธ MOVED ให้คืน Card ไปยัง column เดิม
    if decision == "reject" and old.get("type") == "MOVED":
        project_id = old_row.project_id
        card_id = old.get("card_id")
        from_column_id = old.get("from_column_id")
        if card_id and from_column_id:
            boards = db.scalars(select(Board).where(Board.project_id == project_id).with_for_update()).all()
            for board in boards:
                state = deepcopy(board.state)
                cards = state.get("cards", []) if isinstance(state, dict) else []
                card = next((item for item in cards if item.get("card_id") == card_id), None)
                if card:
                    card["column_id"] = from_column_id
                    board.state = state
                    break

    db.add(Event(event_id=new_id, project_id=old_row.project_id, payload=new_event))
    db.commit()
    return {
        "ok": True,
        "event_id": new_id,
        "supersedes": event_id,
        "status": status,
    }
