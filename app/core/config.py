from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Kanban Research Backend"
    app_env: str = "development"
    debug: bool = True
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/kanban_db"
    admin_email: str = ""
    admin_password: str = ""
    secret_key: str = ""
    # วันที่อ้างอิงของตัวชี้วัด เว้นว่าง = วันนี้ (เวลาไทย) ตั้งเป็น 2026-12-15 เมื่อต้องการให้ตรงกับข้อมูลจำลอง
    as_of_date: str = ""
    # งาน 2: เปิดใช้ต่อเมื่อพร้อม ถ้าปิดอยู่ภาพที่อัปโหลดยังเป็นตัวจำลอง
    track2_enabled: bool = False
    # โฟลเดอร์ราก ที่ embedding.uri ใน card-list อ้างอิง (ทั้งสามงานต้องเห็นที่เดียวกัน)
    track2_root: str = "data"
    cors_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

settings = Settings()
