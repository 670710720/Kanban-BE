from sqlalchemy import ForeignKey, String, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class Board(Base):
    __tablename__ = "boards"

    board_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # เก็บ boardState ตาม JSON contract ที่ Frontend ใช้อยู่
    state: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
