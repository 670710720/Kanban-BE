
import json
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path


# อ่านไฟล์ JSON จากโฟลเดอร์ mock-data
DATA_FILE = (
    Path(__file__).resolve().parents[2]
    / "mock-data"
    / "mockData.json"
)

with DATA_FILE.open("r", encoding="utf-8") as file:
    data = json.load(file)


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


def find_project(project_id: str):
    for project in data["projects"]:
        if project["project_id"] == project_id:
            return project

    return None


def get_board_state(project_id: str, board_id: str):
    project = find_project(project_id)

    if project is None:
        return None

    board_state = project.get("board_state")

    if board_state is None or board_state.get("board_id") != board_id:
        return None

    return deepcopy(board_state)


def list_project_events(project_id: str):
    project = find_project(project_id)

    if project is None:
        raise NotFoundError("project_not_found")

    return deepcopy(project.get("events", []))


def decide_event(event_id: str, decision: str, reviewer: str):
    if decision not in ("confirm", "reject"):
        raise ConflictError("invalid_decision")

    # ค้นหา Event ต้นฉบับ
    target_project = None
    old_event = None

    for project in data["projects"]:
        for event in project.get("events", []):
            if event["event_id"] == event_id:
                target_project = project
                old_event = event
                break

        if old_event is not None:
            break

    if old_event is None:
        raise NotFoundError("unknown_event")

    project_events = target_project.get("events", [])

    # ตรวจสอบว่า Event นี้ถูกตัดสินไปแล้วหรือยัง
    already_reviewed = any(
        event.get("supersedes") == event_id
        for event in project_events
    )

    if already_reviewed:
        raise ConflictError("event_already_reviewed")

    # สร้าง Event ใหม่ โดยไม่แก้ Event เดิม
    new_event = deepcopy(old_event)

    new_event["event_id"] = f"{event_id}-r"
    new_event["status"] = (
        "applied" if decision == "confirm" else "rejected"
    )

    new_event["supersedes"] = event_id

    now = datetime.now(
        timezone(timedelta(hours=7))
    ).isoformat()

    new_event["recorded_at"] = now
    new_event["decision"] = {
        "source": (
            "human_confirmed"
            if decision == "confirm"
            else "human_rejected"
        ),
        "reviewer": reviewer,
        "reviewed_at": now,
    }

    # กรณีปฏิเสธการย้าย ให้ Card กลับไป Column เดิม
    if decision == "reject" and old_event.get("type") == "MOVED":
        board_state = target_project.get("board_state", {})

        for card in board_state.get("cards", []):
            if card.get("card_id") == old_event.get("card_id"):
                from_column_id = old_event.get("from_column_id")

                if from_column_id:
                    card["column_id"] = from_column_id

                break

    project_events.append(new_event)

    return {
    "ok": True,
    "event_id": new_event["event_id"],
    "supersedes": event_id,
    "status": new_event["status"],
}
