from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.board import Board

def get_board_state(db: Session, project_id: str, board_id: str):
    board = db.scalar(
        select(Board).where(Board.project_id == project_id, Board.board_id == board_id)
    )
    return board.state if board else None
