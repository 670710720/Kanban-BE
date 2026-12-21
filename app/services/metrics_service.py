"""คำนวณตัวชี้วัดจาก event log (พอร์ตจาก frontend/src/metrics.js ผลต้องตรงกัน)
นิยามตามหน้าของอาจารย์: https://plearnjai.com/pm269/08-kanban.html
ความละเอียดเวลา = 1 วัน (นับวันที่ถ่ายภาพ), นับเฉพาะ event ที่ applied หลังตัดบรรทัดที่ถูก supersedes"""
import math
from datetime import date, datetime, timedelta

DEFAULT_STUCK_DAYS = 5
MIN_STUCK_DAYS = 3
MIN_SAMPLES_FOR_SLE = 5


def _d(iso: str) -> str:
    return iso[:10]


def diff_days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def add_days(d: str, n: int) -> str:
    return (date.fromisoformat(d) + timedelta(days=n)).isoformat()


def effective_applied(events: list[dict]) -> list[dict]:
    superseded = {e["supersedes"] for e in events if e.get("supersedes")}
    rows = [e for e in events if e["event_id"] not in superseded and e.get("status") == "applied"]
    return sorted(rows, key=lambda e: (e["occurred_at"], e["event_id"]))


def effective_events(events: list[dict]) -> list[dict]:
    superseded = {e["supersedes"] for e in events if e.get("supersedes")}
    return [e for e in events if e["event_id"] not in superseded]


def _roles(columns) -> dict:
    """role ของแต่ละคอลัมน์: waiting = ยังไม่เริ่ม / active = กำลังทำ (นับ WIP) / done = เสร็จ
    ถ้าข้อมูลไม่มี role ให้ใช้ตำแหน่ง (แรก = waiting, ท้าย = done, ที่เหลือ = active)"""
    out = {}
    for i, c in enumerate(columns):
        out[c["column_id"]] = c.get("role") or ("waiting" if i == 0 else "done" if i == len(columns) - 1 else "active")
    return out


def _replay(events, columns, as_of):
    roles = _roles(columns)
    applied = [e for e in effective_applied(events) if _d(e["occurred_at"]) <= as_of]
    first_day = _d(applied[0]["occurred_at"]) if applied else None
    cards: dict[str, dict] = {}
    for e in applied:
        d = _d(e["occurred_at"])
        c = cards.get(e["card_id"])
        if e["type"] == "NEW":
            c = {"id": e["card_id"], "text": e.get("text_after") or "", "col": e.get("to_column_id"),
                 "state": "active", "start": None, "done": None, "start_known": True, "log": []}
            if roles.get(e.get("to_column_id")) != "waiting" and d == first_day:
                c["start_known"] = False  # อยู่ในงานกำลังทำตั้งแต่ภาพแรก ไม่รู้วันเริ่มจริง
            cards[e["card_id"]] = c
        if c is None:
            continue
        if e["type"] == "MOVED":
            c["col"] = e.get("to_column_id")
        if e["type"] == "RESTORED":
            c["col"] = e.get("to_column_id")
            c["state"] = "active"
        if e["type"] == "EDITED":
            c["text"] = e.get("text_after") or c["text"]
        if e["type"] == "REMOVED":
            c["state"] = "removed"
        if roles.get(c["col"]) != "waiting" and not c["start"]:
            c["start"] = d
        if roles.get(c["col"]) == "done" and c["state"] == "active":
            c["done"] = c["done"] or d
        else:
            c["done"] = None
        c["log"].append((d, c["col"], c["state"]))
    return list(cards.values())


def _state_at(card, day):
    r = None
    for d, col, st in card["log"]:
        if d <= day:
            r = (col, st)
        else:
            break
    return r


def _p85(values):
    if not values:
        return None
    s = sorted(values)
    return s[math.ceil(0.85 * len(s)) - 1]


def compute_metrics(events, columns, as_of, board_state=None, cfd_days=14, weeks=3) -> dict:
    cards = _replay(events, columns, as_of)
    roles = _roles(columns)
    wip_cols = [c["column_id"] for c in columns if roles[c["column_id"]] == "active"]
    active = [c for c in cards if c["state"] == "active"]

    def count_in(col, day):
        n = 0
        for c in cards:
            r = _state_at(c, day)
            if r and r[1] == "active" and r[0] == col:
                n += 1
        return n

    cards_by_column = {c["column_id"]: count_in(c["column_id"], as_of) for c in columns}
    wip_by_column = [{"column_id": i, "count": cards_by_column[i]} for i in wip_cols]
    wip_total = sum(x["count"] for x in wip_by_column)

    done_cards = [c for c in active if c["done"]]
    throughput_weekly = []
    for k in range(weeks - 1, -1, -1):
        end = add_days(as_of, -7 * k)
        start = add_days(end, -6)
        throughput_weekly.append({"start": start, "end": end,
                                  "count": sum(1 for c in done_cards if start <= c["done"] <= end)})

    samples = [diff_days(c["start"], c["done"]) for c in done_cards if c["start"] and c["start_known"]]
    avg = round(sum(samples) / len(samples) * 10) / 10 if samples else None
    sle = _p85(samples)
    use_sle = len(samples) >= MIN_SAMPLES_FOR_SLE and sle is not None
    threshold = max(sle if use_sle else DEFAULT_STUCK_DAYS, MIN_STUCK_DAYS)

    not_seen = set()
    if board_state:
        for c in board_state.get("cards", []):
            if c.get("state") == "active" and c.get("last_seen_snapshot_id") != board_state.get("as_of_snapshot_id"):
                not_seen.add(c["card_id"])
    col_name = {c["column_id"]: c.get("name", c["column_id"]) for c in columns}

    stuck_rows = sorted(
        [(c, diff_days(c["start"], as_of)) for c in active
         if c["start"] and not c["done"] and c["col"] in wip_cols],
        key=lambda x: -x[1])
    stuck = []
    for c, age in stuck_rows:
        if age < threshold:
            continue
        ns = c["id"] in not_seen
        stuck.append({
            "card_id": c["id"], "text": c["text"], "column_id": c["col"], "age_days": age,
            "age_is_lower_bound": not c["start_known"], "not_seen_in_latest": ns,
            "reason": f"อยู่ใน {col_name.get(c['col'], c['col'])} {'' if c['start_known'] else 'อย่างน้อย '}{age} วัน"
                      f" (เกณฑ์ {threshold} วัน){' · ไม่พบในภาพล่าสุด' if ns else ''}",
        })

    bottleneck_column_id, bottleneck_basis = None, None
    if wip_by_column:
        top = sorted(wip_by_column, key=lambda x: -x["count"])[0]
        if top["count"] >= 3:
            before = count_in(top["column_id"], add_days(as_of, -7))
            if top["count"] >= before:
                bottleneck_column_id = top["column_id"]
                bottleneck_basis = {"count": top["count"], "count_7d_ago": before}

    days = [add_days(as_of, i - (cfd_days - 1)) for i in range(cfd_days)]
    cfd = {"days": days, "columns": [
        {"column_id": col["column_id"], "counts": [count_in(col["column_id"], d) for d in days]}
        for col in columns]}

    return {
        "as_of_date": as_of, "wip_total": wip_total, "wip_by_column": wip_by_column,
        "cards_by_column": cards_by_column,
        "throughput_per_week": throughput_weekly[-1]["count"], "throughput_weekly": throughput_weekly,
        "done_total": len(done_cards), "cycle_time_days_avg": avg, "cycle_time_sle_days": sle,
        "cycle_time_samples": len(samples), "stuck_threshold_days": threshold,
        "stuck_threshold_source": "sle" if use_sle else "default", "stuck": stuck,
        "bottleneck_column_id": bottleneck_column_id, "bottleneck_basis": bottleneck_basis, "cfd": cfd,
    }


def moved_in_latest_snapshot(project: dict) -> int | None:
    """จำนวน card ที่ย้ายคอลัมน์ในภาพล่าสุด เทียบกับภาพก่อน (นับเฉพาะ applied)
    None = มีภาพที่ประมวลผลแล้วไม่ถึง 2 ภาพ จึงไม่มีภาพก่อนให้เทียบ"""
    snaps = [s for s in project.get("snapshots", []) if s.get("status") == "processed"]
    if len(snaps) < 2:
        return None
    latest = max(snaps, key=lambda s: datetime.fromisoformat(s["taken_at"]))["snapshot_id"]
    return len({e["card_id"] for e in effective_applied(project.get("events", []))
                if e["type"] == "MOVED" and e.get("snapshot_id") == latest})


def health_summary(project: dict, as_of: str) -> dict:
    """ฟิลด์สรุปต่อโครงการสำหรับหน้าภาพรวม คำนวณสดจากข้อมูล (ไม่ใช้ค่าที่เก็บไว้)
    health: no_data = ยังไม่เคยส่งภาพ / red = วันที่ไม่ส่งภาพหรือไม่ขยับ >= 6 / yellow = >= 3 / green = น้อยกว่านั้น"""
    columns = project["boards"][0]["columns"]
    snaps = [s["taken_at"][:10] for s in project.get("snapshots", []) if s.get("status") == "processed"]
    applied = effective_applied(project.get("events", []))
    last_snap = max(snaps) if snaps else None
    last_move = max((_d(e["occurred_at"]) for e in applied), default=None)
    last_col_move = max((_d(e["occurred_at"]) for e in applied if e["type"] == "MOVED"), default=None)
    ds = diff_days(last_snap, as_of) if last_snap else None
    dm = diff_days(last_move, as_of) if last_move else None
    cards = [c for c in project.get("board_state", {}).get("cards", []) if c.get("state") == "active"]
    by_col = {c["column_id"]: sum(1 for x in cards if x["column_id"] == c["column_id"]) for c in columns}
    wip = sum(by_col[c["column_id"]] for c in columns if c.get("role") == "active")
    pending = sum(1 for e in effective_events(project.get("events", [])) if e.get("status") == "proposed")
    if ds is None:
        health = "no_data"
    else:
        worst = max(ds, dm if dm is not None else 0)
        health = "red" if worst >= 6 else "yellow" if worst >= 3 else "green"
    return {
        "last_snapshot_date": last_snap, "days_since_snapshot": ds,
        "last_movement_date": last_move, "days_since_movement": dm,
        "last_column_move_date": last_col_move, "pending_review_count": pending,
        "wip": wip, "active_cards": len(cards), "cards_by_column": by_col, "health": health,
        "moved_in_latest_snapshot": moved_in_latest_snapshot(project),
    }
