# api/app/schemas.py
from pydantic import BaseModel, Field
from typing import Optional, List, Dict

# Reusable small pieces
class StepSpec(BaseModel):
    id: str
    type: str
    model: Optional[str] = None
    params: Dict = Field(default_factory=dict)

class WorkflowRequest(BaseModel):
    name: str
    steps: List[StepSpec]
    input: Dict = Field(default_factory=dict)

class LoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class JobStatusStep(BaseModel):
    id: str
    status: str
    output: Optional[Dict] = None
    model: Optional[str] = None

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    steps: List[JobStatusStep]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
