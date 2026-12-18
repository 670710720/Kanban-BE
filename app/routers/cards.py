"""endpoint แก้ผล/แก้การ์ด/เพิ่มการ์ด + ตัดสิน event (ใช้กฎจาก board_rules.py)
ทุกตัวต้องล็อกอิน และ reviewer มาจากบัญชีที่ล็อกอิน ไม่ใช้ค่าที่หน้าเว็บส่งมา"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.routers.auth import current_user, require
from app.services import board_rules as rules
from app.services import repository

router = APIRouter(tags=["Cards"], dependencies=[Depends(require("board_manager"))])

_STATUS = {"unknown_event": 404, "unknown_card": 404, "target_card_not_found": 404,
           "event_already_reviewed": 409, "no_snapshot": 409, "only_new_can_be_merged": 422,
           "invalid_request": 422}


def mutate(db: Session, project: dict | None, fn, *args, missing: str = "unknown_event"):
    """ใช้กฎกับ dict ของโครงการแล้วบันทึกลง DB (ถ้ากฎโยน error จะ rollback และตอบรหัสให้หน้าเว็บ)"""
    if project is None:
        db.rollback()
        raise HTTPException(status_code=404, detail=missing)
    if project.get("completed_at"):
        db.rollback()
        raise HTTPException(status_code=409, detail="project_completed")
    try:
        result = fn(project, *args)
    except rules.RuleError as e:
        db.rollback()
        raise HTTPException(status_code=_STATUS.get(e.code, 400), detail=e.code)
    repository.save_project(db, project)
    return result


def board_project(db: Session, project_id: str, board_id: str) -> dict | None:
    """โหลดโครงการแบบล็อกแถว คืน None ถ้าไม่มีโครงการหรือกระดาน"""
    p = repository.get_project(db, project_id, for_update=True)
    if p is None or p["board_state"].get("board_id") != board_id:
        db.rollback()
        raise HTTPException(status_code=404, detail="board_not_found")
    return p


class DecisionBody(BaseModel):
    decision: Literal["confirm", "reject"]
    reviewer: str = "me"  # ไม่ใช้ค่านี้ ใช้บัญชีที่ล็อกอินแทน


class CorrectBody(BaseModel):
    column_id: str
    text: str
    reviewer: str = "me"


class EditCardBody(CorrectBody):
    color: str | None = None  # ไม่ส่งมา = ใช้สีเดิม


class MergeBody(BaseModel):
    target_card_id: str
    reviewer: str = "me"


class AddCardBody(BaseModel):
    column_id: str
    text: str
    color: str = "yellow"
    reviewer: str = "me"


@router.post("/events/{event_id}/decision")
def decision(event_id: str, body: DecisionBody, user: str = Depends(current_user), db: Session = Depends(get_db)):
    p = repository.get_project_of_event(db, event_id, for_update=True)
    new = mutate(db, p, rules.decide, event_id, body.decision, user)
    return {"ok": True, "event_id": new["event_id"], "supersedes": event_id, "status": new["status"]}


@router.post("/events/{event_id}/correct")
def correct_event(event_id: str, body: CorrectBody, user: str = Depends(current_user), db: Session = Depends(get_db)):
    p = repository.get_project_of_event(db, event_id, for_update=True)
    mutate(db, p, rules.correct, event_id, body.column_id, body.text, user)
    return {"ok": True}


@router.post("/events/{event_id}/merge")
def merge_event(event_id: str, body: MergeBody, user: str = Depends(current_user), db: Session = Depends(get_db)):
    p = repository.get_project_of_event(db, event_id, for_update=True)
    mutate(db, p, rules.merge, event_id, body.target_card_id, user)
    return {"ok": True}


@router.patch("/projects/{project_id}/boards/{board_id}/cards/{card_id}")
def edit_card(project_id: str, board_id: str, card_id: str, body: EditCardBody,
              user: str = Depends(current_user), db: Session = Depends(get_db)):
    p = board_project(db, project_id, board_id)
    mutate(db, p, rules.edit_card, card_id, body.column_id, body.text, user, body.color)
    return {"ok": True}


@router.post("/projects/{project_id}/boards/{board_id}/cards")
def add_card(project_id: str, board_id: str, body: AddCardBody,
             user: str = Depends(current_user), db: Session = Depends(get_db)):
    p = board_project(db, project_id, board_id)
    mutate(db, p, rules.add_card, body.column_id, body.text, body.color, user)
    return {"ok": True}
