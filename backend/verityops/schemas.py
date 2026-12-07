from typing import Annotated, Literal, get_origin, get_args
from uuid import UUID
import hashlib
import json
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TOOLS = ('sales.get_lead', 'sales.create_quote_draft', 'sales.submit_quote')
ID = Annotated[str, Field(pattern=r'^[a-z0-9][a-z0-9_-]{0,63}$')]
VERSION = Annotated[str, Field(pattern=r'^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}$')]

class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', frozen=True, hide_input_in_errors=True)

    @model_validator(mode='before')
    @classmethod
    def exact_literals(cls, value):
        # Pydantic's Literal[1]/Literal[True] equality accepts bool/int aliases.
        if isinstance(value, dict):
            for name, field in cls.model_fields.items():
                if name in value and get_origin(field.annotation) is Literal:
                    if not any(type(value[name]) is type(x) and value[name] == x for x in get_args(field.annotation)):
                        raise ValueError('literal type mismatch')
        return value

class Settings(Strict):
    database_path: str = 'verityops.sqlite3'
    max_database_bytes: int = Field(default=250 * 1024 * 1024, ge=1024)

class LeadArgs(Strict):
    lead_id: ID

class DraftArgs(LeadArgs):
    sku: ID
    quantity: int = Field(ge=1, le=100)
    discount_bps: int = Field(ge=0, le=10000)

class SubmitArgs(Strict):
    quote_id: str

    @field_validator('quote_id')
    @classmethod
    def canonical_uuid(cls, v):
        if str(UUID(v)) != v:
            raise ValueError('canonical UUID required')
        return v

ARGUMENTS = dict(zip(TOOLS, (LeadArgs, DraftArgs, SubmitArgs)))

class Proposal(Strict):
    tool_id: str = Field(max_length=128)
    arguments: dict

class RunContext(Strict):
    execution_id: str
    agent_id: ID
    process_epoch: str

class Constraints(Strict):
    require_assigned_lead: Literal[True] = True
    require_synthetic_classification: Literal[True] = True
    require_same_execution_quote: Literal[True] = True
    quantity_min: int = Field(default=1, ge=1, le=100)
    quantity_max: int = Field(default=100, ge=1, le=100)
    discount_bps_min: int = Field(default=0, ge=0, le=2000)
    discount_bps_max: int = Field(default=2000, ge=0, le=2000)
    currency: Literal['USD'] = 'USD'

    @model_validator(mode='after')
    def ordered(self):
        if self.quantity_min > self.quantity_max or self.discount_bps_min > self.discount_bps_max:
            raise ValueError('invalid limits')
        return self

class Policy(Strict):
    schema_version: Literal[1] = 1
    policy_version: VERSION = 'sales-policy-v1'
    default_effect: Literal['DENY'] = 'DENY'
    agent_grants: dict[str, list[str]]
    constraints: Constraints = Field(default_factory=Constraints)
    approval_required_tools: list[str] = Field(default_factory=lambda: ['sales.submit_quote'])
    approval_ttl_seconds: int = Field(default=300, ge=1, le=300)

    @model_validator(mode='after')
    def inventory(self):
        if set(self.agent_grants) != {'sales-agent'}:
            raise ValueError('unknown principal')
        for items in (*self.agent_grants.values(), self.approval_required_tools):
            if len(items) != len(set(items)) or not set(items) <= set(TOOLS):
                raise ValueError('unknown or duplicate tool')
        if 'sales.submit_quote' not in self.approval_required_tools:
            raise ValueError('submission requires approval')
        return self

class Capability(Strict):
    tool_id: Literal['sales.get_lead', 'sales.create_quote_draft', 'sales.submit_quote']
    tool_schema_version: Literal[1] = 1

class Skill(Strict):
    skill_id: Literal['prepare-sales-quote'] = 'prepare-sales-quote'
    skill_version: Literal[1] = 1
    description: str = Field(max_length=512)
    instruction_ref: Literal['bundled:prepare-sales-quote-v1'] = 'bundled:prepare-sales-quote-v1'
    instruction_digest: str = Field(pattern=r'^[0-9a-f]{64}$')

class Manifest(Strict):
    schema_version: Literal[1] = 1
    agent_id: Literal['sales-agent'] = 'sales-agent'
    manifest_version: VERSION = 'sales-agent-v1'
    display_name: str = Field(default='Synthetic Sales Agent', min_length=1, max_length=128)
    purpose: str = Field(default='Prepare synthetic sales quotes', min_length=1, max_length=512)
    harness: Literal['langgraph'] = 'langgraph'
    capabilities: list[Capability]
    skills: list[Skill]

    @model_validator(mode='after')
    def unique(self):
        if len({x.tool_id for x in self.capabilities}) != len(self.capabilities):
            raise ValueError('duplicate capability')
        if len(self.skills) != 1:
            raise ValueError('one bundled skill required')
        return self

class Result(Strict):
    kind: Literal['executed', 'denied', 'approval_required', 'indeterminate', 'execution_failed', 'outcome_unknown', 'recorded_outcome']
    effect: Literal['ALLOW', 'DENY', 'REQUIRE_APPROVAL', 'INDETERMINATE'] | None = None
    action_id: str | None = None
    decision_id: str | None = None
    receipt_id: str | None = None
    approval_id: str | None = None
    reason_codes: tuple[str, ...] = ()
    recoverable: bool = False
    audit_persisted: bool | None = True
    tool_result: dict | None = None
    status: str | None = None
    error_code: str | None = None

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()

def parse_json(raw: str):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError('duplicate key')
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid number')))
