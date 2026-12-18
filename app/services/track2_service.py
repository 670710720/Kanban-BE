"""เรียกงาน 2 (temporal-sync) ต่อ 1 ภาพ: card-list ของงาน 1 + สถานะกระดาน -> events + สถานะใหม่ + ความจำ
บันทึกทั้งหมดในธุรกรรมเดียว (ถ้าพังไม่บันทึกอะไรเลย และตั้งสถานะภาพเป็น failed)

ลำดับ (ตาม README_T3.md ของงาน 2):
  state = สถานะกระดานจาก DB (รูปแบบงาน 2 อยู่ใน DB อยู่แล้ว) / memory = ความจำของกระดาน
  result, new_memory, _, _ = process_snapshot(doc, state, memory, params, root)
  บันทึก events + สถานะใหม่ (apply_result) + ความจำ + สถานะภาพ"""
import os
import re
from copy import deepcopy

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services import repository


class Track2Error(Exception):
    """code ตรงกับรหัสที่หน้าเว็บรู้จัก"""

    def __init__(self, code: str, status: int = 422, warnings: list | None = None):
        super().__init__(code)
        self.code, self.status, self.warnings = code, status, warnings or []


def _key(x) -> str:
    return re.sub(r"[^0-9a-zA-Zก-๙]", "", str(x or "")).lower()


def remap_columns(doc: dict, columns: list[dict]) -> None:
    """งาน 1 อาจตั้ง column_id/ชื่อไม่เหมือนที่ลงทะเบียนไว้ (เช่น "todo" / "Todo" แทน "col-todo" / "To Do")
    จับคู่ตามลำดับ: column_id ตรงตัว -> รหัส/ชื่อเดียวกันเมื่อตัดตัวอักษรพิเศษและช่องว่าง (ไม่สนตัวพิมพ์ ตัด "col-" ด้วย)
    จับไม่ได้ = ค่าว่าง (งาน 2 ถือว่าอ่านคอลัมน์ไม่ได้)"""
    by_id = {c["column_id"] for c in columns}
    keys: dict[str, str] = {}
    for c in columns:   # เติมจากความเฉพาะน้อยไปมาก ถ้าซ้ำให้ของแรกชนะ
        for k in (_key(c["column_id"].removeprefix("col-")), _key(c["column_id"]), _key(c.get("name"))):
            keys.setdefault(k, c["column_id"])
    mapping = {}
    for col in doc.get("columns", []):
        cid = col.get("column_id")
        mapping[cid] = cid if cid in by_id else keys.get(_key(cid)) or keys.get(_key(col.get("name")))
        col["column_id"] = mapping[cid]
    for c in doc.get("cards", []):
        cid = c.get("column_id")
        c["column_id"] = cid if cid in by_id else mapping.get(cid)


def keep_colors(old_state: dict, new_state: dict) -> None:
    """card ที่มีอยู่แล้วใช้สีเดิม (ถ้าเดิมยังไม่รู้สี ให้ใช้สีจากภาพ)"""
    old = {c["card_id"]: c.get("color") for c in old_state["cards"]}
    for c in new_state["cards"]:
        color = old.get(c["card_id"])
        if color and color.get("name") not in (None, "other"):
            c["color"] = color


def run_card_list(db: Session, project_id: str, board_id: str, snapshot_id: str, card_list: dict) -> dict:
    from temporal_sync.board_rules import apply_result
    from temporal_sync.config import DEFAULTS
    from temporal_sync.daily import process_snapshot
    from temporal_sync.io_loader import load_doc

    p = repository.get_project(db, project_id, for_update=True)
    if p is None or all(b["board_id"] != board_id for b in p["boards"]):
        db.rollback()
        raise Track2Error("board_not_found", 404)
    if p.get("completed_at"):
        db.rollback()
        raise Track2Error("project_completed", 409)
    snap = next((s for s in p["snapshots"] if s["snapshot_id"] == snapshot_id), None)
    if snap is None:
        db.rollback()
        raise Track2Error("snapshot_not_found", 404)
    if snap["status"] == "processed":
        db.rollback()
        return {"ok": True, "duplicate": True}      # ส่งซ้ำ ไม่ประมวลผลซ้ำ
    if snap["status"] == "failed":
        db.rollback()
        raise Track2Error("invalid_request", 409)

    try:
        # BE เป็นเจ้าของรหัสภาพ กระดาน และเวลาถ่าย (ค่าที่ผู้ใช้ส่งตอนอัปโหลด) ไม่ใช้ค่าในไฟล์ของงาน 1
        doc = deepcopy(card_list)
        doc.setdefault("snapshot", {}).update(
            snapshot_id=snapshot_id, project_id=project_id, board_id=board_id, captured_at=snap["taken_at"])
        remap_columns(doc, p["boards"][0]["columns"])
        warnings = []
        doc = load_doc(doc, warn=warnings.append)
        state = p["board_state"]
        memory = repository.load_memory(db, board_id)
        result, new_memory, _, _ = process_snapshot(
            doc, state, memory, dict(DEFAULTS), os.path.abspath(settings.track2_root), warn=warnings.append)
        new_state = apply_result(state, result, doc)
        keep_colors(state, new_state)
    except Exception as ex:
        db.rollback()
        _mark_failed(db, project_id, snapshot_id)
        raise Track2Error("invalid_request", 422, [f"{type(ex).__name__}: {str(ex)[:160]}"])

    try:
        p["board_state"] = new_state
        p["events"] = p["events"] + result["events"]
        snap["status"] = "processed"
        repository.stage_memory(db, board_id, new_memory)
        repository.save_project(db, p)               # commit ครั้งเดียว: สถานะ + events + สถานะภาพ + ความจำ
    except Exception:
        db.rollback()
        _mark_failed(db, project_id, snapshot_id)
        raise
    return {"ok": True, "events": len(result["events"]), "matches": len(result["matches"]), "warnings": warnings}


def _mark_failed(db: Session, project_id: str, snapshot_id: str) -> None:
    p = repository.get_project(db, project_id, for_update=True)
    if p is None:
        return
    for s in p["snapshots"]:
        if s["snapshot_id"] == snapshot_id and s["status"] == "processing":
            s["status"] = "failed"
    repository.save_project(db, p)
