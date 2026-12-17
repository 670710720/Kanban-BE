"""เรียกงาน 1 (รูปกระดาน -> card-list.json) มี 2 แบบ เลือกด้วย TRACK1_MODE ใน .env

  http   (แนะนำ) งาน 1 เปิด server.py ไว้เอง (python server.py --port 8100) BE ส่งรูปไป
         ข้อดี: โมเดลหนัก (torch, GPU) ไม่อยู่ในโปรเซสของ BE และ BE รีสตาร์ทโดยไม่ต้องโหลดโมเดลใหม่
  python เรียก Track1Pipeline ตรง ๆ ในโปรเซสของ BE (ต้องมี torch และ weights ในเครื่องเดียวกัน)

ทั้งสองแบบ: BE ส่งรหัสภาพ/กระดาน/โครงการ/เวลาถ่ายของตัวเองไปให้ งาน 1 จะได้ใช้รหัสเดียวกัน
embedding ใน card-list อ้างอิงจากโฟลเดอร์ out/ ของงาน 1 -> TRACK2_ROOT ต้องชี้ไปที่โฟลเดอร์นั้น"""
import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

from app.core.config import settings


class Track1Error(Exception):
    pass


def extract_card_list(image: bytes, filename: str, content_type: str, *, project_id: str, board_id: str,
                      snapshot_id: str, captured_at: str) -> dict:
    mode = settings.track1_mode
    if mode == "http":
        return _via_http(image, filename, content_type, project_id, board_id, snapshot_id, captured_at)
    if mode == "python":
        return _via_python(image, filename, project_id, board_id, snapshot_id, captured_at)
    raise Track1Error("TRACK1_MODE ต้องเป็น http หรือ python")


def _via_http(image, filename, content_type, project_id, board_id, snapshot_id, captured_at) -> dict:
    qs = urllib.parse.urlencode({"project_id": project_id, "board_id": board_id, "snapshot_id": snapshot_id,
                                 "captured_at": captured_at, "filename": filename})
    req = urllib.request.Request(f"{settings.track1_url.rstrip('/')}/card-list?{qs}", data=image, method="POST",
                                 headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=settings.track1_timeout) as r:   # งาน 1 แนะนำอย่างน้อย 5 นาที
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise Track1Error(f"งาน 1 ตอบ {e.code}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise Track1Error(f"เรียกงาน 1 ไม่สำเร็จ ({type(e).__name__})") from e


_pipeline = None
_lock = threading.Lock()   # ใช้ GPU ร่วมกัน ทำทีละรูป


def _via_python(image, filename, project_id, board_id, snapshot_id, captured_at) -> dict:
    global _pipeline
    with _lock:
        if _pipeline is None:   # โหลดโมเดลครั้งแรกใช้เวลา 20-40 วินาที
            sys.path.insert(0, os.path.join(settings.track1_dir, "track1"))
            from pipeline import Track1Pipeline
            _pipeline = Track1Pipeline()
        doc, _ = _pipeline.process(image, project_id=project_id, board_id=board_id, snapshot_id=snapshot_id,
                                   captured_at=captured_at, filename=filename)
        return doc
