# Kanban Research – Backend

Backend (FastAPI + PostgreSQL) ของโปรเจกต์ Wall-to-Digital Kanban (Track 3: Platform & Dashboard)
รับภาพกระดานจากหน้าเว็บ → ส่งให้งาน 1 อ่านเป็น card-list → ส่งให้งาน 2 ตรวจการเปลี่ยนแปลง → เก็บ event และสถานะกระดานในฐานข้อมูล → คำนวณตัวชี้วัดให้ Dashboard

อ้างอิงนิยามตัวชี้วัด: https://plearnjai.com/pm269/08-kanban.html

## 1. ภาพรวมการทำงาน

```
หน้าเว็บ (React)  ──/api──▶  Backend (FastAPI)  ──▶  PostgreSQL
                               │
                               ├─ งาน 1 (track1_service, server.py พอร์ต 8100)  ภาพ → card-list.json
                               └─ งาน 2 (temporal_sync)  card-list → events + สถานะกระดาน
```

- Event log เป็นแบบ append-only: การยืนยัน/แก้/รวมโดยคนจะเพิ่มบรรทัดใหม่ (`<event_id>-r`) พร้อม `supersedes` ไม่แก้บรรทัดเดิม
- ตัวชี้วัดใช้เฉพาะ event ที่ `status = applied` หลังตัดบรรทัดที่ถูก supersedes รายการที่รอยืนยัน (`proposed`) ยังไม่นับ
- สถานะกระดานในฐานข้อมูลเก็บตามรูปแบบของงาน 2 (`board-state.schema.json`) และแปลงเป็นรูปแบบของหน้าเว็บตอนตอบ `/state`
- ตัวตนผู้ตัดสินมาจาก session ที่ล็อกอิน ไม่รับค่า `reviewer` จากฝั่งเว็บ

## 2. โครงสร้างโปรเจกต์

```text
app/
  main.py                  สร้างแอป, CORS, ลงทะเบียน router (prefix /api)
  core/config.py           อ่านค่าจาก .env
  core/database.py         SQLAlchemy engine / session
  models/                  projects, boards, board_columns, snapshots, events, board_memory
  routers/
    auth.py                login / logout / me + สิทธิ์ตาม role (require)
    projects.py            โครงการ, portfolio, metrics, complete/reopen
    boards.py              GET state ของกระดาน
    events.py              GET events, ส่งออก event-log.jsonl
    cards.py               ยืนยัน/แก้/รวม event, เพิ่ม/แก้ card
    snapshots.py           อัปโหลดภาพ, สถานะประมวลผล, รับ card-list
  services/
    repository.py          โหลด/บันทึกโครงการจากฐานข้อมูล
    board_rules.py         กติกาแก้กระดาน (decision, correct, merge, edit, add)
    metrics_service.py     ตัวชี้วัด Dashboard และสรุปต่อโครงการ
    state_format.py        แปลงสถานะรูปแบบงาน 2 → รูปแบบหน้าเว็บ
    track1_service.py      เรียกงาน 1 (http หรือ python)
    track2_service.py      เรียกงาน 2 แล้วบันทึกผล
    snapshot_job.py        งานเบื้องหลังหลังอัปโหลดภาพ (งาน 1 → งาน 2)
seeds/                     SQL สร้างตารางและข้อมูลจำลอง
mock-data/mockData.json    ข้อมูลจำลองต้นฉบับ
uploads/                   ภาพที่อัปโหลด (สร้างเอง ห้าม commit)
```

## 3. ติดตั้งและรัน (Windows PowerShell)

ต้องมี Python 3.13+ และ PostgreSQL

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # แล้วแก้ค่าตามหัวข้อ 4
uvicorn app.main:app --reload --reload-dir app
```

- เอกสาร API (Swagger): http://localhost:8000/docs
- ถ้า PowerShell ไม่ยอมรันสคริปต์: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`
- ต้องติดตั้ง `python-multipart` ด้วย (ใช้รับไฟล์ภาพ) ให้อยู่ใน `requirements.txt`

## 4. ตั้งค่า `.env`

ห้าม commit ไฟล์ `.env` รหัสผ่านจริงอยู่ในไฟล์นี้เท่านั้น

```env
APP_ENV=development                 # production = คุกกี้เป็น secure (ต้องใช้ HTTPS)
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/kanban_db
CORS_ORIGINS=http://localhost:5173  # หลายค่าคั่นด้วย ,
SECRET_KEY=...                      # สตริงสุ่มยาว ๆ ใช้เซ็น session

ADMIN_EMAIL=...                     # ผู้ดูแลกระดาน (board_manager)
ADMIN_PASSWORD=...
EXECUTIVE_EMAIL=...                 # ผู้บริหาร (executive)
EXECUTIVE_PASSWORD=...

AS_OF_DATE=2026-12-15               # วันที่อ้างอิงของตัวชี้วัด เว้นว่าง = วันนี้ (เวลาไทย)

TRACK2_ENABLED=false                # true = ประมวลผลภาพด้วยงาน 1 + 2
TRACK2_ROOT=...                     # โฟลเดอร์ out/ ของงาน 1 (ที่เก็บ embedding) ใช้ / ไม่ใส่เครื่องหมายคำพูด
TRACK1_MODE=http                    # http (แนะนำ) | python | เว้นว่าง = ไม่เรียกงาน 1
TRACK1_URL=http://localhost:8100
TRACK1_TIMEOUT=600
```

- สร้างค่า `SECRET_KEY`: `python -c "import secrets;print(secrets.token_urlsafe(48))"`
- บัญชีที่เว้นว่างใน `.env` จะล็อกอินไม่ได้ รีสตาร์ท BE หลังแก้ `.env`
- `AS_OF_DATE=2026-12-15` ใช้เมื่อทดสอบด้วยข้อมูลจำลอง (วันที่ของข้อมูลชุดนั้น)

## 5. ฐานข้อมูลและข้อมูลจำลอง

1. สร้างฐานข้อมูล `kanban_db` ใน PostgreSQL (pgAdmin หรือ psql)
2. รัน SQL ในโฟลเดอร์ `seeds/` ด้วย pgAdmin (Query Tool → เปิดไฟล์ → Execute) ทุกไฟล์รันซ้ำได้ ไม่ซ้ำข้อมูล

| ไฟล์ | ใช้ทำอะไร |
|---|---|
| `seed_mockdata.sql` | สร้างตารางทั้งหมด + ข้อมูลจำลอง 8 โครงการ (รูปแบบสถานะของงาน 2) |
| `seed_set_b.sql` | ข้อมูลจำลองชุด B: 56 ทีม ถ่ายวันละ 3 รอบ 8 วัน (ใช้ทดสอบตัวกรองหน้าภาพรวม) |
| `migrate_projects.sql` | เพิ่มคอลัมน์ `due_date`, `completed_at`, `deleted_at` ให้ตาราง `projects` เดิม (ไม่จำเป็นถ้ารัน `seed_mockdata.sql` แล้ว) |

ข้อความ NOTICE "already exists, skipping" เป็นเรื่องปกติ

## 6. สิทธิ์ตามบทบาท (role)

| role | หน้าที่ |
|---|---|
| `board_manager` (ผู้ดูแลกระดาน) | ส่งภาพ ยืนยันผล แก้ card สร้าง/แก้/ลบโครงการ |
| `executive` (ผู้บริหาร) | ดูภาพรวม Dashboard กระดาน ประวัติ และเป็นคนเดียวที่ยืนยันว่าโครงการเสร็จ/เปิดอีกครั้ง |

- role อ่านจาก `.env` ทุกครั้ง ไม่เก็บใน cookie และไม่รับจากฝั่งเว็บ
- ไม่ได้ล็อกอิน → 401 / ไม่มีสิทธิ์ → **403** พร้อม `{"detail": "forbidden"}` (ห้ามใช้ 401 เพราะหน้าเว็บจะถือว่า session หมดอายุ)
- session: cookie httpOnly, samesite=lax, อายุ 12 ชั่วโมง

## 7. API (ทุก path ขึ้นต้นด้วย `/api`)

`{board}` = `/projects/{project_id}/boards/{board_id}`

| API | ใช้ทำอะไร | board_manager | executive |
|---|---|:-:|:-:|
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` | เข้า/ออกระบบ, ผู้ใช้ปัจจุบัน `{email, role}` | ✓ | ✓ |
| `GET /projects` | รายการโครงการ | ✓ | ✓ |
| `GET /portfolio` | ภาพรวมทุกโครงการ (รวม `moved_in_latest_snapshot`) | ✓ | ✓ |
| `GET {board}/state` | สถานะกระดาน | ✓ | ✓ |
| `GET /projects/{id}/events` | ประวัติ event | ✓ | ✓ |
| `GET /events/export[?project_id=]` | ดาวน์โหลด `event-log.jsonl` | ✓ | ✓ |
| `GET /projects/{id}/metrics` | ตัวชี้วัด Dashboard | – | ✓ |
| `POST /projects/{id}/complete`, `/reopen` | ยืนยันว่าเสร็จ / เปิดอีกครั้ง | – | ✓ |
| `POST /projects`, `PATCH /projects/{id}`, `DELETE /projects/{id}` | สร้าง/แก้/ลบ (ลบแบบซ่อน `deleted_at`) | ✓ | – |
| `POST {board}/cards`, `PATCH {board}/cards/{card_id}` | เพิ่ม card / แก้หรือย้าย card (แก้สีด้วย `color`, ไม่ส่ง = ใช้สีเดิม) | ✓ | – |
| `POST /events/{id}/decision`, `/correct`, `/merge` | ยืนยัน / แก้ / รวม card ใหม่ | ✓ | – |
| `POST {board}/snapshots` | ส่งภาพ (JPG/PNG ไม่เกิน 15 MB) | ✓ | – |
| `GET /snapshots/{id}/status` | สถานะประมวลผลภาพ | ✓ | – |
| `POST {board}/snapshots/{id}/card-list` | ส่งผลจากงาน 1 เข้ามาเอง (ต้องเปิด `TRACK2_ENABLED`) | ✓ | – |

โครงการที่ยืนยันว่าเสร็จแล้ว (`completed_at`) จะแก้กระดาน/ส่งภาพไม่ได้ → 409 `project_completed` ชื่อโครงการซ้ำ → 409 `duplicate_name` ข้อผิดพลาดตอบเป็น `{"detail": "<code>"}` ตามรหัสที่หน้าเว็บแปลข้อความไว้

สีของ card ที่รับได้: `yellow, pink, blue, green, orange, purple, white, other` (ค่าอื่น → 422 `invalid_request`) และสีที่คนแก้ไว้จะไม่ถูกทับเมื่อส่งภาพใหม่

## 8. เชื่อมงาน 1 และงาน 2

เปิดด้วย `TRACK2_ENABLED=true` และ `TRACK1_MODE=http`

1. **ติดตั้งงาน 2** ใน venv ของ BE: `pip install "<โฟลเดอร์ที่มี pyproject.toml ของ temporal-sync>"` (ถ้าไม่ได้ติดตั้งจะขึ้น `ModuleNotFoundError: temporal_sync`)
2. **รันงาน 1** แยก (venv ของงาน 1 เอง) ตั้ง `OPENROUTER_API_KEY` ใน `track1_service/.env` ของงาน 1 แล้วรัน `python server.py --port 8100` ตอนเริ่มต้องเห็น `ocr={'engine': 'gemma4-grid', 'backend': 'openrouter', ...}`
3. ตั้ง `TRACK2_ROOT` ให้ชี้โฟลเดอร์ `out/` ของงาน 1 (BE กับงาน 1 ต้องเห็นโฟลเดอร์นี้ร่วมกัน จึงต้องอยู่เครื่องเดียวกัน)
4. ตอนอัปโหลดภาพ BE ตอบทันที แล้วทำงานเบื้องหลัง: งาน 1 → งาน 2 → บันทึก events + สถานะ + ความจำของกระดาน ในธุรกรรมเดียว หน้าเว็บดูสถานะที่ `GET /snapshots/{id}/status`
5. การจับคู่คอลัมน์จากงาน 1: ใช้ `column_id` ตรงก่อน ไม่ตรงก็เทียบชื่อแบบตัดสัญลักษณ์/ตัวพิมพ์ ("Todo" = "To Do" = `col-todo`) ไม่พบ → ไม่ระบุคอลัมน์ กระดานควรมี 5 คอลัมน์มาตรฐาน: Backlog, To Do, Doing, Review, Done
6. ภาพที่ประมวลผลไม่สำเร็จจะเป็น `failed` ส่งใหม่ด้วยเวลาถ่ายเดิมได้ ส่งภาพเดิมซ้ำที่ประมวลผลแล้วจะตอบ `{"ok": true, "duplicate": true}`
7. งาน 1 ใช้ OpenRouter ที่คิดเงิน ตั้งวงเงินที่ key และอย่าใส่ key ใน BE หรือ repo นี้

ถ้าไม่เปิด `TRACK2_ENABLED` ภาพที่อัปโหลดจะยังไม่ถูกประมวลผล (ใช้ดูหน้าอื่นด้วยข้อมูลจำลองได้ตามปกติ)

## 9. ตรวจว่าระบบทำงาน

- เปิด `/docs` ได้ → BE รัน
- ล็อกอินด้วยสองบัญชี แล้วเรียก `GET /api/auth/me` ต้องได้ `role` ถูกต้อง
- `GET /api/portfolio` ต้องมีโครงการจาก seed
- ตรวจว่าใช้ฐานข้อมูลจริง: เพิ่ม card จากหน้าเว็บ แล้วดูในตาราง `events` ของ pgAdmin
- ยังไม่มีชุดทดสอบอัตโนมัติใน repo นี้

## 10. ส่งออก event log

ดาวน์โหลดไฟล์ `event-log.jsonl` (บรรทัดละ 1 event) ได้ที่ `GET /api/events/export` (ใส่ `?project_id=...` เพื่อเอาโครงการเดียว) ต้องล็อกอิน สัดส่วน event ที่คนต้องยืนยัน/แก้ดูจาก `decision.source` (`auto`, `human_confirmed`, `human_corrected`)
หรือ dump ตารางเดียวด้วย `pg_dump -t events --no-owner` (ดูวิธีในปุ่ม Backup ของ pgAdmin)

## 11. Deploy

- หน้าเว็บ: Vercel/Cloudflare Pages ตั้ง `VITE_USE_MOCK=false` และให้ `/api/*` ถูก proxy ไปที่ BE (เช่น `rewrites` ใน `vercel.json`) เพื่อให้คุกกี้ล็อกอินอยู่โดเมนเดียวกัน
- BE: Build `pip install -r requirements.txt` / Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- `DATABASE_URL` ต้องขึ้นต้น `postgresql+psycopg://` ถ้าใช้ Supabase ให้ใช้ connection string แบบ pooler
- ตั้ง `APP_ENV=production` และใส่รหัสผ่านกับ `SECRET_KEY` ในหน้า Environment ของผู้ให้บริการ ห้ามใส่ในโค้ด
- งาน 1 + 2 ต้องรันเครื่องเดียวกับ BE (ใช้โฟลเดอร์ embedding ร่วมกัน) ถ้าไม่ย้ายขึ้นด้วย ให้ตั้ง `TRACK2_ENABLED=false`

## 12. ข้อควรระวังด้านความปลอดภัย

- ห้าม commit: `.env`, `.venv/`, `uploads/`, น้ำหนักโมเดลของงาน 1 (`best.pth` ~176 MB), ไฟล์ dump ที่มีข้อมูลจริง
- ทุก API ต้องล็อกอิน CORS ระบุ origin ชัดเจนพร้อม credentials
- ถ้าเคยรีเซ็ตรหัสผ่าน Postgres ด้วยโหมด trust ใน `pg_hba.conf` ต้องคืนค่าเดิมหลังเสร็จ
- รหัส `admin@example.com` / `admin1234` ในหน้าเว็บเป็นของโหมดจำลองเท่านั้น ห้ามใช้เป็นรหัสจริง
