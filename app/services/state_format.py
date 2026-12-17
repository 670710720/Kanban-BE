"""แปลงสถานะกระดาน (รูปแบบงาน 2 ที่เก็บใน DB) เป็นรูปแบบที่หน้าเว็บใช้ ทางเดียว (หน้าเว็บอ่านอย่างเดียว)

  color  {name, hex}                -> "pink"
  recent_snapshots [{snapshot_id,..}] -> ["snap-..", ...]
ฟิลด์อื่นคงเดิม (bbox ที่หน้าเว็บไม่ได้ใช้ก็ส่งไปด้วยได้)"""
from copy import deepcopy


def to_fe_state(state: dict) -> dict:
    out = deepcopy(state)
    for c in out.get("cards", []):
        col = c.get("color")
        if isinstance(col, dict):
            c["color"] = col.get("name") or "other"
        c.pop("pending_events", None)  # ข้อมูลภายในของงาน 2 หน้าเว็บใช้ event log แทน
    out["recent_snapshots"] = [r["snapshot_id"] if isinstance(r, dict) else r for r in out.get("recent_snapshots", [])]
    return out
