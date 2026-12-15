
from fastapi import APIRouter, HTTPException

from app.services.mock_data_service import get_board_state

router = APIRouter(tags=["Boards"])


@router.get("/projects/{project_id}/boards/{board_id}/state")
def read_board_state(project_id: str, board_id: str):
    state = get_board_state(project_id, board_id)

    if state is None:
        raise HTTPException(
            status_code=404,
            detail="board_not_found"
        )

    return state
