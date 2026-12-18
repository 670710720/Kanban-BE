"""กฎอัปเดตกระดานเมื่อคนตัดสินหรือแก้ผล (พอร์ตจาก frontend/src/boardRules.js ตามข้อเสนอ v0.7 ข้อ 3, 6, 8)
- event log เพิ่มบรรทัดอย่างเดียว ไม่แก้ของเก่า
- ยืนยัน = บรรทัดใหม่ supersedes + applied; ปฏิเสธ = supersedes + rejected แล้วย้อนผลของ event เดิม
- card ที่คนเพิ่มเอง card_id ขึ้นต้นด้วย card-manual-
ทุกฟังก์ชันรับ `project` = dict ของโครงการใน mockData (มี events, board_state, snapshots, boards)"""
import itertools
import time
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=7))
COLORS = {"yellow", "pink", "blue", "green", "orange", "purple", "white", "other"}
_seq = itertools.count(1)


class RuleError(Exception):
    """code ตรงกับรหัสที่หน้าเว็บรู้จัก (ใส่ใน detail ของ HTTP error)"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _uid() -> str:
    return f"{int(time.time() * 1000)}-{next(_seq)}"


def _now() -> str:
    return datetime.now(TZ).isoformat()


def _board(project):
    return project["board_state"]


def _find_card(project, card_id):
    return next((c for c in _board(project)["cards"] if c["card_id"] == card_id), None)


def _column_ids(project) -> set[str]:
    return {c["column_id"] for b in project["boards"] for c in b["columns"]}


def _check_column(project, column_id):
    if column_id not in _column_ids(project):
        raise RuleError("invalid_request")


def _clean_text(text) -> str:
    t = (text or "").strip()
    if not t:
        raise RuleError("invalid_request")
    return t


def parse_time(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


def latest_taken_at(project) -> str | None:
    sid = _board(project).get("as_of_snapshot_id")
    snap = next((s for s in project.get("snapshots", []) if s["snapshot_id"] == sid), None)
    return snap["taken_at"] if snap else None


def open_event(project, event_id):
    ev = next((e for e in project["events"] if e["event_id"] == event_id), None)
    if ev is None:
        raise RuleError("unknown_event")
    if ev.get("status") != "proposed" or any(e.get("supersedes") == event_id for e in project["events"]):
        raise RuleError("event_already_reviewed")
    return ev


def _write_decision(project, ev, status, source, reviewer):
    now = _now()
    new = {**ev, "event_id": f"{ev['event_id']}-r", "supersedes": ev["event_id"], "recorded_at": now,
           "status": status, "decision": {"source": source, "reviewer": reviewer, "reviewed_at": now}}
    project["events"].append(new)
    for c in _board(project)["cards"]:  # งาน 2 เก็บ event ที่รอยืนยันไว้ในการ์ด ตัดสินแล้วต้องเอาออก
        if c.get("pending_events"):
            c["pending_events"] = [x for x in c["pending_events"] if x.get("event_id") != ev["event_id"]]
    return new


def _undo(card, ev):
    if not card:
        return
    t = ev.get("type")
    if t == "MOVED":
        card["column_id"] = ev.get("from_column_id")
    elif t == "REMOVED":
        card["state"] = "active"
    elif t == "EDITED":
        card["text"] = ev.get("text_before")
    elif t == "RESTORED":
        card["state"] = "removed"


def _color_name(color):
    return color.get("name") if isinstance(color, dict) else color


def _write_human(project, card, type_, at, reviewer, column_id=None, text=None):
    column_id = column_id if column_id is not None else card["column_id"]
    text = text if text is not None else card["text"]
    now = _now()
    project["events"].append({
        "schema_version": "1.0", "event_id": f"evt-human-{_uid()}", "supersedes": None,
        "project_id": project["project_id"], "board_id": _board(project)["board_id"],
        "snapshot_id": at["snapshot_id"], "occurred_at": at["occurred_at"], "recorded_at": now,
        "type": type_, "card_id": card["card_id"], "note_id": at.get("note_id"),
        "from_column_id": None if type_ == "NEW" else card["column_id"], "to_column_id": column_id,
        "text_before": None if type_ == "NEW" else card["text"], "text_after": text,
        "color": _color_name(card.get("color")),
        "match": None if type_ == "NEW" else {"score": 1, "method": "human"},
        "confidence": 1, "status": "applied",
        "decision": {"source": "human_corrected", "reviewer": reviewer, "reviewed_at": now},
    })
    card["column_id"], card["text"], card["state"] = column_id, text, "active"


def _write_changes(project, card, column_id, text, at, reviewer):
    if column_id != card["column_id"]:
        _write_human(project, card, "MOVED", at, reviewer, column_id=column_id)
    if text != card["text"]:
        _write_human(project, card, "EDITED", at, reviewer, text=text)


def decide(project, event_id, decision, reviewer):
    ev = open_event(project, event_id)
    if decision == "confirm":
        return _write_decision(project, ev, "applied", "human_confirmed", reviewer)
    new = _write_decision(project, ev, "rejected", "human_confirmed", reviewer)
    _undo(_find_card(project, ev["card_id"]), ev)
    return new


def correct(project, event_id, column_id, text, reviewer):
    ev = open_event(project, event_id)
    card = _find_card(project, ev["card_id"])
    if card is None:
        raise RuleError("unknown_card")
    _check_column(project, column_id)
    value = _clean_text(text)
    at = {"snapshot_id": ev["snapshot_id"], "occurred_at": ev["occurred_at"], "note_id": ev.get("note_id")}
    _write_decision(project, ev, "rejected", "human_confirmed", reviewer)
    _undo(card, ev)
    if ev["type"] == "NEW":
        _write_human(project, card, "NEW", at, reviewer, column_id=column_id, text=value)
    else:
        if ev["type"] == "RESTORED":
            _write_human(project, card, "RESTORED", at, reviewer, column_id=column_id)
        _write_changes(project, card, column_id, value, at, reviewer)


def merge(project, event_id, target_card_id, reviewer):
    ev = open_event(project, event_id)
    if ev["type"] != "NEW":
        raise RuleError("only_new_can_be_merged")
    target = _find_card(project, target_card_id)
    if target is None or target_card_id == ev["card_id"]:
        raise RuleError("target_card_not_found")
    dup = _find_card(project, ev["card_id"])
    column_id = dup["column_id"] if dup else ev.get("to_column_id")
    moved = column_id != target["column_id"]
    _write_decision(project, ev, "rejected", "human_confirmed" if moved else "human_corrected", reviewer)
    if moved:
        at = {"snapshot_id": ev["snapshot_id"], "occurred_at": ev["occurred_at"], "note_id": ev.get("note_id")}
        _write_human(project, target, "MOVED", at, reviewer, column_id=column_id)
    if dup:
        for k in ("bbox", "embedding", "last_seen_snapshot_id", "last_seen_at"):
            target[k] = dup.get(k)
        _board(project)["cards"] = [c for c in _board(project)["cards"] if c is not dup]


def _current_at(project):
    occurred = latest_taken_at(project)
    if not occurred:
        raise RuleError("no_snapshot")
    return {"snapshot_id": _board(project)["as_of_snapshot_id"], "occurred_at": occurred}


def edit_card(project, card_id, column_id, text, reviewer, color=None):
    card = _find_card(project, card_id)
    if card is None:
        raise RuleError("unknown_card")
    _check_column(project, column_id)
    value = _clean_text(text)
    if color is not None and color not in COLORS:
        raise RuleError("invalid_request")
    _write_changes(project, card, column_id, value, _current_at(project), reviewer)
    if color is not None and color != _color_name(card.get("color")):
        card["color"] = {"name": color, "hex": None}


def add_card(project, column_id, text, color, reviewer):
    value = _clean_text(text)
    _check_column(project, column_id)
    if color not in COLORS:
        raise RuleError("invalid_request")
    at = _current_at(project)
    card = {"card_id": f"card-manual-{_uid()}", "column_id": column_id, "text": value,
            "color": {"name": color, "hex": None},
            "bbox": None, "embedding": None, "column_confidence": None, "pending_events": [], "state": "active",
            "last_seen_snapshot_id": at["snapshot_id"], "last_seen_at": at["occurred_at"]}
    _write_human(project, card, "NEW", at, reviewer)
    _board(project)["cards"].append(card)
