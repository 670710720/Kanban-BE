"""POST /projects/{pid}/boards/{bid}/snapshots (อัปโหลดภาพ), GET /snapshots/{id}/status

ส่วนประมวลผลภาพยังเป็นตัวจำลอง: เก็บไฟล์ไว้แล้วให้สถานะค่อย ๆ เดินตามเวลา
จุดที่ต้องเปลี่ยนเป็นงาน track 2 ทำเครื่องหมาย TODO(track2) ไว้"""
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.routers.auth import current_user, require
from app.core.config import settings
from app.services import board_rules, repository, snapshot_job
from app.services.track2_service import Track2Error, run_card_list

router = APIRouter(tags=["Snapshots"], dependencies=[Depends(require("board_manager"))])

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"  # อย่า commit โฟลเดอร์นี้
ALLOWED = {"image/jpeg", "image/png"}
MAX_BYTES = 15 * 1024 * 1024
_jobs: dict[str, dict] = {}


@router.post("/projects/{project_id}/boards/{board_id}/snapshots")
async def upload_snapshot(project_id: str, board_id: str, file: UploadFile = File(...),
                          taken_at: str = Form(...), background: BackgroundTasks = None, db: Session = Depends(get_db)):
    p = repository.get_project(db, project_id, for_update=True)
    if p is None or all(b["board_id"] != board_id for b in p["boards"]):
        db.rollback()
        raise HTTPException(status_code=404, detail="board_not_found")
    if p.get("completed_at"):
        db.rollback()
        raise HTTPException(status_code=409, detail="project_completed")
    if file.content_type not in ALLOWED:
        raise HTTPException(status_code=415, detail="only_jpeg_or_png")
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="file_too_large")
    try:
        taken = board_rules.parse_time(taken_at)
    except ValueError:
        raise HTTPException(status_code=422, detail="bad_taken_at")
    # ห้ามใส่เวลาถ่ายล่วงหน้า (เผื่อนาฬิกาเครื่องคลาดเคลื่อนได้ 5 นาที)
    if taken > datetime.now(timezone.utc) + timedelta(minutes=5):
        db.rollback()
        raise HTTPException(status_code=422, detail="future_taken_at")
    # ภาพต้องใหม่กว่าภาพล่าสุดที่ส่งไว้ (ไม่นับภาพที่ล้มเหลว)
    times = [board_rules.parse_time(s["taken_at"]) for s in p["snapshots"] if s["status"] != "failed"]
    if times and taken <= max(times):
        db.rollback()
        raise HTTPException(status_code=409, detail="stale_base")

    snapshot_id = f"snap-{uuid.uuid4().hex[:12]}"
    UPLOAD_DIR.mkdir(exist_ok=True)
    ext = ".png" if file.content_type == "image/png" else ".jpg"
    image_path = UPLOAD_DIR / f"{snapshot_id}{ext}"
    image_path.write_bytes(content)  # ชื่อไฟล์สร้างเอง ไม่ใช้ชื่อจากผู้ใช้
    # TODO(track2): เรียก process_snapshot(...) ของงาน 2 ตรงนี้ (แนะนำรันใน background task)
    _jobs[snapshot_id] = {"started": time.time(), "fail": "fail" in (file.filename or "").lower()}
    # บันทึกภาพลง DB (status = processing) TODO(track2): เมื่อ pipeline เสร็จให้เปลี่ยนเป็น processed / failed
    p["snapshots"].append({"snapshot_id": snapshot_id, "taken_at": taken.isoformat(), "status": "processing"})
    repository.save_project(db, p)
    if settings.track2_enabled and settings.track1_mode:
        # ตอบหน้าเว็บทันที แล้วรันงาน 1 -> งาน 2 เบื้องหลัง (หน้าเว็บถามสถานะต่อ)
        background.add_task(snapshot_job.run, project_id, board_id, snapshot_id, str(image_path),
                            file.content_type, taken.isoformat())
    return {"snapshot_id": snapshot_id}


@router.get("/snapshots/{snapshot_id}/status")
def snapshot_status(snapshot_id: str, db: Session = Depends(get_db)):
    j = None if settings.track2_enabled else _jobs.get(snapshot_id)
    if j is None:
        # เซิร์ฟเวอร์เพิ่งรีสตาร์ท ตัวจับเวลาหาย: ดูจากสถานะใน DB แทน
        from app.models import Snapshot
        row = db.get(Snapshot, snapshot_id)
        if row is None:
            raise HTTPException(status_code=404, detail="snapshot_not_found")
        failed = row.status == "failed"
        st = snapshot_job.stage.get(snapshot_id)
        if failed:
            steps = ["done", "failed", "waiting", "waiting"]
        elif row.status == "processed":
            steps = ["done"] * 4
        else:   # งาน 1 กำลังอ่านภาพ / งาน 2 กำลังจับคู่
            steps = ["done", "done", "running", "waiting"] if st == "t2" else ["done", "running", "waiting", "waiting"]
        return {"state": "failed" if failed else "done" if row.status == "processed" else "processing",
                "steps": steps, "warnings": snapshot_job.errors.get(snapshot_id, [])}
    t = time.time() - j["started"]
    # TODO(track2): แทนที่การเดาด้วยเวลา ด้วยสถานะจริงของ pipeline
    if j["fail"] and t > 1.5:
        return {"state": "failed", "steps": ["done", "failed", "waiting", "waiting"],
                "warnings": ["ภาพเบลอ ตรวจไม่พบขอบกระดาน"]}
    stage = 1 if t < 1 else 2 if t < 2.5 else 3 if t < 4 else 4
    steps = ["done" if i < stage else "running" if i == stage else "waiting" for i in range(4)]
    return {"state": "done" if stage == 4 else "processing", "steps": steps, "warnings": []}


@router.post("/projects/{project_id}/boards/{board_id}/snapshots/{snapshot_id}/card-list")
def receive_card_list(project_id: str, board_id: str, snapshot_id: str, card_list: dict,
                      db: Session = Depends(get_db)):
    """งาน 1 ส่ง card-list ของภาพนี้มา -> เรียกงาน 2 -> อัปเดตกระดาน (ต้องเปิด TRACK2_ENABLED=true)"""
    if not settings.track2_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        return run_card_list(db, project_id, board_id, snapshot_id, card_list)
    except Track2Error as e:
        raise HTTPException(status_code=e.status, detail=e.code)