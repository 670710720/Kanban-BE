from typing import Literal
from pydantic import BaseModel, Field

class EventDecisionRequest(BaseModel):
    decision: Literal["confirm", "reject"]
    reviewer: str = Field(default="me", min_length=1, max_length=100)

class EventDecisionResponse(BaseModel):
    ok: bool
    event_id: str
    supersedes: str
    status: Literal["applied", "rejected"]
