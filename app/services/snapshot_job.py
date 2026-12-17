"""งานเบื้องหลังหลังอัปโหลดภาพ: งาน 1 (อ่านภาพ) -> งาน 2 (จับคู่ + event) -> บันทึกลง DB
หน้าเว็บถามสถานะที่ GET /snapshots/{id}/status ระหว่างรอ"""
from pathlib import Path

from app.core.database import SessionLocal
from app.services import track1_service
from app.services.track2_service import Track2Error, _mark_failed, run_card_list

stage: dict[str, str] = {}          # snapshot_id -> "t1" | "t2" (อยู่ในหน่วยความจำ หายตอนรีสตาร์ท)
errors: dict[str, list[str]] = {}   # snapshot_id -> ข้อความเตือน/สาเหตุที่ล้มเหลว


def run(project_id: str, board_id: str, snapshot_id: str, image_path: str, content_type: str, taken_at: str) -> None:
    try:
        stage[snapshot_id] = "t1"
        path = Path(image_path)
        doc = track1_service.extract_card_list(
            path.read_bytes(), path.name, content_type,
            project_id=project_id, board_id=board_id, snapshot_id=snapshot_id, captured_at=taken_at)
        stage[snapshot_id] = "t2"
        with SessionLocal() as db:
            run_card_list(db, project_id, board_id, snapshot_id, doc)
    except Exception as ex:
        if isinstance(ex, Track2Error):
            errors[snapshot_id] = ex.warnings or [ex.code]
        else:
            errors[snapshot_id] = [str(ex)[:200] or type(ex).__name__]
        with SessionLocal() as db:       # ภาพที่ยัง processing อยู่ -> failed (ถ้า run_card_list ตั้งไว้แล้วจะไม่ซ้ำ)
            _mark_failed(db, project_id, snapshot_id)
    finally:
        stage.pop(snapshot_id, None)
