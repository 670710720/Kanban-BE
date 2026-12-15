# Kanban Research - Backend

Backend สำหรับระบบวิเคราะห์และติดตามการเปลี่ยนแปลงของ Kanban Board จากภาพ โดยทำหน้าที่จัดการข้อมูลโครงการ กระดาน การ์ด เหตุการณ์ (Events) การตรวจสอบผลลัพธ์ และเชื่อมต่อกับ Planka

## 1. Project Overview

ระบบ Backend มีหน้าที่หลักดังนี้

- จัดการข้อมูล Project และ Board
- รับข้อมูล Snapshot จากระบบประมวลผลภาพ (Task 1)
- เรียกใช้งานระบบตรวจจับการเปลี่ยนแปลง (Task 2)
- จัดเก็บข้อมูล Cards และ Event Logs
- จัดการการตรวจสอบและยืนยัน Events โดยผู้ใช้ (Event Review)
- จัดเตรียมข้อมูลสำหรับ Dashboard และ Analytics
- เชื่อมต่อและ Sync ข้อมูลกับ Planka
- จัดการฐานข้อมูลและสถานะปัจจุบันของ Kanban Board

## 2. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend Programming Language |
| FastAPI | Backend API Framework |
| PostgreSQL | Database |
| SQLAlchemy | Database ORM (TODO: ยืนยันการเลือกใช้) |
| Pydantic | Data Validation |
| Planka API | Kanban Board Integration |
| Pytest | Testing |

## 3. Project Structure

```text
kanban-backend/
│
├── app/
│   ├── main.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── database.py
│   │   └── security.py
│   │
│   ├── models/
│   │   ├── project.py
│   │   ├── board.py
│   │   ├── card.py
│   │   ├── snapshot.py
│   │   ├── event.py
│   │   ├── review.py
│   │   └── sync_outbox.py
│   │
│   ├── schemas/
│   │   ├── project.py
│   │   ├── board.py
│   │   ├── card.py
│   │   ├── event.py
│   │   └── snapshot.py
│   │
│   ├── routers/
│   │   ├── projects.py
│   │   ├── boards.py
│   │   ├── cards.py
│   │   ├── snapshots.py
│   │   ├── events.py
│   │   ├── reviews.py
│   │   ├── dashboard.py
│   │   └── webhooks.py
│   │
│   ├── services/
│   │   ├── project_service.py
│   │   ├── board_service.py
│   │   ├── snapshot_service.py
│   │   ├── event_service.py
│   │   ├── review_service.py
│   │   └── analytics_service.py
│   │
│   ├── integrations/
│   │   ├── task2/
│   │   │   └── processor.py
│   │   │
│   │   └── planka/
│   │       ├── client.py
│   │       ├── project_sync.py
│   │       ├── board_sync.py
│   │       └── card_sync.py
│   │
│   └── workers/
│       └── planka_sync_worker.py
│
├── mock-data/
│   └── mockData.json
│
├── seeds/
│   └── load_mock_data.py
│
├── migrations/
│
├── tests/
│
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

> หมายเหตุ: โครงสร้างนี้เป็นโครงสร้างเป้าหมาย สามารถปรับเปลี่ยนได้ตามการพัฒนาจริง

## 4. System Architecture

ระบบ Backend ทำหน้าที่เป็นตัวกลางระหว่าง Frontend, ฐานข้อมูล, ระบบประมวลผลภาพ และ Planka

```text
                  Frontend
                      |
                      v
                FastAPI Backend
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
      PostgreSQL   Task 2      Planka API
          |       Processor        |
          |           |            |
          +-----------+------------+
                      |
                 Event Review
                      |
                  Dashboard
```

### Main Components

**1. Frontend**

ส่ง Request มายัง Backend เพื่อเรียกดูข้อมูล Project, Board, Cards, Events และ Dashboard

**2. PostgreSQL**

จัดเก็บข้อมูลหลักของระบบ เช่น Projects, Boards, Cards, Snapshots, Events และข้อมูลการตรวจสอบ

**3. Task 2 Processor**

เรียกใช้งานผ่าน Python โดยตรง (Direct Import) เพื่อวิเคราะห์ความแตกต่างระหว่าง Snapshot และสร้าง Event Logs

**4. Planka API**

ใช้สำหรับเชื่อมต่อและ Sync ข้อมูล Kanban Board ระหว่างระบบ Backend กับ Planka

## 5. Installation

### Requirements

ก่อนเริ่มต้นใช้งาน ควรติดตั้งโปรแกรมดังต่อไปนี้

- Python 3.11 ขึ้นไป (TODO: กำหนดเวอร์ชันที่ใช้จริง)
- PostgreSQL
- Git
- pip

### 5.1 Clone Repository

```bash
git clone <BACKEND_REPOSITORY_URL>
cd kanban-backend
```

### 5.2 Create Virtual Environment

```bash
python -m venv venv
```

Activate Virtual Environment

**Windows**

```bash
venv\Scripts\activate
```

**macOS / Linux**

```bash
source venv/bin/activate
```

### 5.3 Install Dependencies

```bash
pip install -r requirements.txt
```

### 5.4 Configure Environment Variables

สร้างไฟล์ `.env` จาก `.env.example`

```bash
cp .env.example .env
```

ตัวอย่าง Environment Variables:

```env
# Application
APP_NAME=Kanban Research Backend
APP_ENV=development
DEBUG=True

# Database
DATABASE_URL=postgresql://username:password@localhost:5432/kanban_db

# Planka
PLANKA_BASE_URL=http://localhost:3000
PLANKA_API_TOKEN=

# Shared Storage
SHARED_STORAGE_PATH=./storage
```

> ปรับค่าให้ตรงกับ Environment ที่ใช้งานจริง และห้าม Commit ไฟล์ `.env` ที่มีข้อมูลลับขึ้น Git

### 5.5 Run Backend

```bash
uvicorn app.main:app --reload
```

เมื่อเริ่มต้นใช้งานสำเร็จ สามารถเข้าถึง API ได้ที่

- Backend: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## 6. API Endpoints

ตัวอย่าง API หลักที่ Backend จะให้บริการ

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/projects` | ดึงรายการ Projects |
| POST | `/api/projects` | สร้าง Project |
| GET | `/api/boards` | ดึงรายการ Boards |
| POST | `/api/boards` | สร้าง Board |
| GET | `/api/cards` | ดึงรายการ Cards |
| POST | `/api/snapshots` | ส่งข้อมูล Snapshot |
| GET | `/api/events` | ดึงรายการ Events |
| POST | `/api/events/{id}/confirm` | ยืนยัน Event |
| POST | `/api/events/{id}/reject` | ปฏิเสธ Event |
| POST | `/api/events/{id}/correct` | แก้ไข Event |
| GET | `/api/dashboard/...` | ดึงข้อมูล Dashboard |

> รายละเอียด Request และ Response จะกำหนดเพิ่มเติมตาม API Contract ของระบบ

## 7. Task 2 Integration

Backend เชื่อมต่อกับ Task 2 ผ่าน Python Function โดยตรง ไม่จำเป็นต้องสร้าง HTTP API แยกสำหรับ Task 2

ตัวอย่างรูปแบบการเรียกใช้งาน:

```python
from app.integrations.task2.processor import process_snapshot

result, new_memory = process_snapshot(
    doc=doc,
    state=state,
    memory=memory,
    params=params,
    root=root
)
```

### Processing Flow

1. Backend รับข้อมูล Snapshot จาก Task 1
2. ตรวจสอบข้อมูลและ Snapshot ที่ใช้งานอยู่
3. โหลด State และ Memory ของ Board
4. ส่งข้อมูลไปประมวลผลด้วย Task 2
5. รับผลลัพธ์และ Event Logs
6. ตรวจสอบความถูกต้องของข้อมูล
7. บันทึกผลลง PostgreSQL
8. ส่ง Events ไปยังระบบ Event Review

**Important:** Backend เป็นผู้รับผิดชอบการจัดการ State และการบันทึกข้อมูลลงฐานข้อมูล ส่วน Task 2 ทำหน้าที่วิเคราะห์และส่งผลลัพธ์กลับมาเท่านั้น

## 8. Planka Integration

ระบบใช้ Planka เป็นเครื่องมือสำหรับแสดงและจัดการ Kanban Board โดย Backend จะเชื่อมต่อผ่าน Planka REST API

แนวทางการ Sync ข้อมูลในระยะแรก:

- Backend เป็นแหล่งข้อมูลหลัก (Source of Truth)
- Backend ส่งข้อมูล Cards และ Events ที่ผ่านการยืนยันไปยัง Planka
- ใช้ Sync Queue หรือ Outbox สำหรับจัดการงานที่ต้อง Sync
- หาก Sync ไม่สำเร็จ สามารถ Retry ได้
- ไม่แก้ไขฐานข้อมูลภายในของ Planka โดยตรง

## 9. Event Management

ระบบรองรับ Event ประเภทต่าง ๆ ดังนี้

| Event Type | Description |
|---|---|
| NEW | พบ Card ใหม่ |
| MOVED | Card มีการเปลี่ยนตำแหน่ง |
| EDITED | ข้อมูล Card มีการเปลี่ยนแปลง |
| REMOVED | ไม่พบ Card ในภาพ |
| RESTORED | Card กลับมาปรากฏอีกครั้ง |

Event จะมีสถานะสำหรับการตรวจสอบ เช่น

- `proposed` - รอการตรวจสอบจากผู้ใช้
- `applied` - ผ่านการยืนยันและนำไปใช้งานแล้ว
- `rejected` - ถูกปฏิเสธ

ระบบจะนำ Event ที่ผ่านการยืนยัน (`applied`) ไปใช้ในการอัปเดตข้อมูลหลักและ Sync กับ Planka

## 10. Mock Data

ภายใน Repository มีโฟลเดอร์ `mock-data/` สำหรับจัดเก็บข้อมูลตัวอย่างที่ใช้ในการพัฒนาและทดสอบระบบ

```text
mock-data/
└── mockData.json
```

สามารถใช้ข้อมูลตัวอย่างเพื่อ:

- ทดสอบการรับข้อมูล Project และ Board
- ทดสอบการแสดงผล Cards
- ทดสอบ Event Logs
- ทดลองการทำงานของ Backend ก่อนเชื่อมต่อระบบจริง

ไฟล์ `seeds/load_mock_data.py` ใช้สำหรับนำข้อมูลตัวอย่างเข้าสู่ฐานข้อมูล (TODO: พัฒนาสคริปต์ Seed)

## 11. Testing

ใช้ Pytest สำหรับทดสอบการทำงานของ Backend

ติดตั้ง:

```bash
pip install pytest
```

รันทดสอบ:

```bash
pytest
```

## 12. Development Guidelines

แนวทางในการพัฒนาระบบร่วมกันภายในทีม

1. แยกการทำงานตามหน้าที่ของแต่ละ Folder
2. ใช้ `routers/` สำหรับจัดการ API Endpoints
3. ใช้ `services/` สำหรับ Business Logic
4. ใช้ `models/` สำหรับโครงสร้างข้อมูลฐานข้อมูล
5. ใช้ `schemas/` สำหรับตรวจสอบและกำหนดรูปแบบข้อมูล Request/Response
6. ใช้ `integrations/` สำหรับเชื่อมต่อระบบภายนอก
7. ไม่ควรแก้ไข State ของ Board โดยตรงจาก Task 2
8. ทุก Event ที่ผ่านการตรวจสอบควรมีประวัติการเปลี่ยนแปลง
9. ไม่ Commit ไฟล์ `.env` หรือข้อมูลลับลง Repository

## 13. License

TODO: ระบุ License ของโครงการ