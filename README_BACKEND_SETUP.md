# Backend starter (API contract from Frontend)

ชุดเริ่มต้นนี้รองรับ API ที่พบใน `api.js`:

- `GET /api/projects/{projectId}/boards/{boardId}/state`
- `GET /api/projects/{projectId}/events`
- `POST /api/events/{eventId}/decision`

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

สร้างฐานข้อมูล PostgreSQL ชื่อ `kanban_db` แล้วคัดลอก `.env.example` เป็น `.env` และแก้ `DATABASE_URL` ให้ตรงกับเครื่อง

```powershell
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Docs: http://localhost:8000/docs

## Data loading

API อ่าน Board state และ Events จากตาราง `boards` และ `events` ตามลำดับ
ต้องนำข้อมูลตัวอย่างจาก `mockData.json` เข้า DB ก่อน จึงจะเห็นข้อมูลในหน้าเว็บได้

โครงสร้างเริ่มต้นที่คาดหวังจาก mock data คือ:
- `boardState`: object ที่มี `cards` array (แต่ละ card มี `card_id`, `column_id`)
- `events`: array ของ event objects (แต่ละรายการมี `event_id`, `type`, `card_id`, `status`)

เนื่องจากยังไม่ได้รับไฟล์ `mockData.json` ในชุดไฟล์รอบนี้ จึงยังไม่ได้เขียน seed loader เพื่อไม่เดาโครงสร้างข้อมูลจริง

## Important

- Event log เป็น append-only: การ review จะเพิ่ม Event ใหม่พร้อม `supersedes` และไม่แก้ payload เดิม
- การปฏิเสธ `MOVED` จะคืน Card ไป `from_column_id` หากพบ Card ใน Board state
- `create_all()` ใช้เพื่อเริ่มพัฒนาเท่านั้น; ก่อนใช้งานจริงควรเพิ่ม Alembic migrations
- Task 2 direct import และ Planka sync ยังไม่ได้รวมใน starter นี้
