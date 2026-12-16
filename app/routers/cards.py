"""endpoint แก้ผล/แก้การ์ด/เพิ่มการ์ด + ตัดสิน event (ใช้กฎจาก board_rules.py)
ทุกตัวต้องล็อกอิน และ reviewer มาจากบัญชีที่ล็อกอิน ไม่ใช้ค่าที่หน้าเว็บส่งมา"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.routers.auth import current_user
from app.services import board_rules as rules
from app.services.mock_data_service import data, find_project

router = APIRouter(tags=["Cards"], dependencies=[Depends(current_user)])

_STATUS = {"unknown_event": 404, "unknown_card": 404, "target_card_not_found": 404,
           "event_already_reviewed": 409, "no_snapshot": 409, "only_new_can_be_merged": 422,
           "invalid_request": 422}


def run(fn, *args):
    try:
        return fn(*args)
    except rules.RuleError as e:
        raise HTTPException(status_code=_STATUS.get(e.code, 400), detail=e.code)


def project_of_event(event_id: str) -> dict:
    for p in data["projects"]:
        if any(e["event_id"] == event_id for e in p.get("events", [])):
            return p
    raise HTTPException(status_code=404, detail="unknown_event")


def project_of_board(project_id: str, board_id: str) -> dict:
    p = find_project(project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    if p["board_state"].get("board_id") != board_id:
        raise HTTPException(status_code=404, detail="board_not_found")
    return p


class DecisionBody(BaseModel):
    decision: Literal["confirm", "reject"]
    reviewer: str = "me"  # ไม่ใช้ค่านี้ ใช้บัญชีที่ล็อกอินแทน


class CorrectBody(BaseModel):
    column_id: str
    text: str
    reviewer: str = "me"


class MergeBody(BaseModel):
    target_card_id: str
    reviewer: str = "me"


class AddCardBody(BaseModel):
    column_id: str
    text: str
    color: str = "yellow"
    reviewer: str = "me"


@router.post("/events/{event_id}/decision")
def decision(event_id: str, body: DecisionBody, user: str = Depends(current_user)):
    p = project_of_event(event_id)
    new = run(rules.decide, p, event_id, body.decision, user)
    return {"ok": True, "event_id": new["event_id"], "supersedes": event_id, "status": new["status"]}


@router.post("/events/{event_id}/correct")
def correct_event(event_id: str, body: CorrectBody, user: str = Depends(current_user)):
    run(rules.correct, project_of_event(event_id), event_id, body.column_id, body.text, user)
    return {"ok": True}


@router.post("/events/{event_id}/merge")
def merge_event(event_id: str, body: MergeBody, user: str = Depends(current_user)):
    run(rules.merge, project_of_event(event_id), event_id, body.target_card_id, user)
    return {"ok": True}


@router.patch("/projects/{project_id}/boards/{board_id}/cards/{card_id}")
def edit_card(project_id: str, board_id: str, card_id: str, body: CorrectBody, user: str = Depends(current_user)):
    run(rules.edit_card, project_of_board(project_id, board_id), card_id, body.column_id, body.text, user)
    return {"ok": True}


@router.post("/projects/{project_id}/boards/{board_id}/cards")
def add_card(project_id: str, board_id: str, body: AddCardBody, user: str = Depends(current_user)):
    run(rules.add_card, project_of_board(project_id, board_id), body.column_id, body.text, body.color, user)
    return {"ok": True}
