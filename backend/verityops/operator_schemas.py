from typing import Literal
from pydantic import Field
from .schemas import Strict, ID

class Login(Strict):
    bootstrap_secret: str = Field(min_length=1,max_length=256,repr=False)

class TaskParameters(Strict):
    lead_id: ID
    sku: ID
    quantity: int = Field(ge=1,le=100)
    requested_discount_bps: int = Field(ge=0,le=10000)

class StartRequest(Strict):
    agent_id: Literal['sales-agent']
    task_type: Literal['prepare_and_submit_quote']
    parameters: TaskParameters
    instruction_text: str = Field(default='',max_length=2048,repr=False)

class ApprovalChoice(Strict):
    decision: Literal['approve','reject']
    scope_digest: str = Field(pattern=r'^[0-9a-f]{64}$')

class Empty(Strict):
    pass
