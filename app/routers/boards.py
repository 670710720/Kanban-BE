from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.routers.auth import current_user
from app.services import repository
from app.services.state_format import to_fe_state

router = APIRouter(tags=["Boards"], dependencies=[Depends(current_user)])


@router.get("/projects/{project_id}/boards/{board_id}/state")
def read_board_state(project_id: str, board_id: str, db: Session = Depends(get_db)):
    p = repository.get_project(db, project_id)
    if p is None or p["board_state"].get("board_id") != board_id:
        raise HTTPException(status_code=404, detail="board_not_found")
    return to_fe_state(p["board_state"])
