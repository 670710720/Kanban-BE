"""POST /projects/{pid}/boards/{bid}/snapshots (อัปโหลดภาพ), GET /snapshots/{id}/status,
POST /events/{id}/merge (ปฏิเสธ NEW แล้วรวมเข้ากับการ์ดเดิม)

ส่วนประมวลผลภาพยังเป็นตัวจำลอง: เก็บไฟล์ไว้แล้วให้สถานะค่อย ๆ เดินตามเวลา
จุดที่ต้องเปลี่ยนเป็นงาน track 2 ทำเครื่องหมาย TODO(track2) ไว้"""
import time
import uuid
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.routers.auth import current_user
from app.services.mock_data_service import ConflictError, NotFoundError, data, find_project

router = APIRouter(tags=["Snapshots"], dependencies=[Depends(current_user)])

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"  # อย่า commit โฟลเดอร์นี้
ALLOWED = {"image/jpeg", "image/png"}
MAX_BYTES = 15 * 1024 * 1024
_jobs: dict[str, dict] = {}


@router.post("/projects/{project_id}/boards/{board_id}/snapshots")
async def upload_snapshot(project_id: str, board_id: str, file: UploadFile = File(...), taken_at: str = Form(...)):
    p = find_project(project_id)
    if p is None or all(b["board_id"] != board_id for b in p["boards"]):
        raise HTTPException(status_code=404, detail="board_not_found")
    if file.content_type not in ALLOWED:
        raise HTTPException(status_code=415, detail="only_jpeg_or_png")
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="file_too_large")
    try:
        datetime.fromisoformat(taken_at.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=422, detail="bad_taken_at")

    snapshot_id = f"snap-{uuid.uuid4().hex[:12]}"
    UPLOAD_DIR.mkdir(exist_ok=True)
    ext = ".png" if file.content_type == "image/png" else ".jpg"
    (UPLOAD_DIR / f"{snapshot_id}{ext}").write_bytes(content)  # ชื่อไฟล์สร้างเอง ไม่ใช้ชื่อจากผู้ใช้
    # TODO(track2): เรียก process_snapshot(...) ของงาน 2 ตรงนี้ (แนะนำรันใน background task)
    _jobs[snapshot_id] = {"started": time.time(), "fail": "fail" in (file.filename or "").lower()}
    return {"snapshot_id": snapshot_id}


@router.get("/snapshots/{snapshot_id}/status")
def snapshot_status(snapshot_id: str):
    j = _jobs.get(snapshot_id)
    if j is None:
        raise HTTPException(status_code=404, detail="snapshot_not_found")
    t = time.time() - j["started"]
    # TODO(track2): แทนที่การเดาด้วยเวลา ด้วยสถานะจริงของ pipeline
    if j["fail"] and t > 1.5:
        return {"state": "failed", "steps": ["done", "failed", "waiting", "waiting"],
                "warnings": ["ภาพเบลอ ตรวจไม่พบขอบกระดาน"]}
    stage = 1 if t < 1 else 2 if t < 2.5 else 3 if t < 4 else 4
    steps = ["done" if i < stage else "running" if i == stage else "waiting" for i in range(4)]
    return {"state": "done" if stage == 4 else "processing", "steps": steps, "warnings": []}


class MergeBody(BaseModel):
    target_card_id: str
    reviewer: str = "me"


@router.post("/events/{event_id}/merge")
def merge_new_into_card(event_id: str, body: MergeBody, user: str = Depends(current_user)):
    project, old = None, None
    for p in data["projects"]:
        for e in p.get("events", []):
            if e["event_id"] == event_id:
                project, old = p, e
    if old is None:
        raise HTTPException(status_code=404, detail="unknown_event")
    if old.get("type") != "NEW":
        raise HTTPException(status_code=422, detail="only_new_can_be_merged")
    events = project["events"]
    if any(e.get("supersedes") == event_id for e in events):
        raise HTTPException(status_code=409, detail="event_already_reviewed")
    cards = project["board_state"]["cards"]
    target = next((c for c in cards if c["card_id"] == body.target_card_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="target_card_not_found")

    now = datetime.now(timezone(timedelta(hours=7))).isoformat()
    new = deepcopy(old)
    new.update({"event_id": f"{event_id}-r", "status": "rejected", "supersedes": event_id, "recorded_at": now,
                # reviewer มาจากบัญชีที่ล็อกอิน ไม่ใช้ค่าที่หน้าเว็บส่งมา
                "decision": {"source": "human_confirmed", "reviewer": user, "reviewed_at": now}})
    events.append(new)
    project["board_state"]["cards"] = [c for c in cards if c["card_id"] != old.get("card_id")]
    target["last_seen_snapshot_id"] = old.get("snapshot_id")
    target["last_seen_at"] = old.get("occurred_at")
    return {"ok": True}
