from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


# Auth
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    organization_name: Optional[str] = Field(default=None, max_length=150)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]
    organization: Dict[str, Any]


# Projects
class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = ""
    status: str = "active"


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = None
    status: Optional[str] = None


# Models
class ModelCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=150)
    provider: str = "synthetic"
    model_identifier: str = Field(min_length=1, max_length=150)
    environment: str = "development"
    endpoint_url: Optional[str] = None
    reported_version: str = "1.0.0"
    monitoring_status: str = "active"
    is_synthetic: bool = True


class ModelUpdate(BaseModel):
    name: Optional[str] = None
    environment: Optional[str] = None
    endpoint_url: Optional[str] = None
    reported_version: Optional[str] = None
    monitoring_status: Optional[str] = None


# Monitoring
class MonitorRequestIn(BaseModel):
    project_id: str
    model_id: str
    request_id: Optional[str] = None
    status: str = "success"
    status_code: int = 200
    latency_ms: float = Field(ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    reported_model_version: Optional[str] = None
    error_category: Optional[str] = None
    is_synthetic: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


# Evaluations
class EvalCaseIn(BaseModel):
    prompt: str = Field(min_length=3)
    expected_answer: Optional[str] = None
    required_keywords: List[str] = Field(default_factory=list)
    min_length: int = 1
    max_length: int = 2000
    check_mode: str = "keyword"


class EvalDatasetCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=150)
    description: str = ""
    is_synthetic: bool = True
    cases: List[EvalCaseIn] = Field(default_factory=list)


class EvalRunRequest(BaseModel):
    model_id: str
    dataset_id: str
    quality_mode: str = "normal"  # normal, degraded


# Incidents
class IncidentCreate(BaseModel):
    project_id: str
    model_id: Optional[str] = None
    incident_type: str = "manual"
    severity: str = "medium"
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    evidence: Dict[str, Any] = Field(default_factory=dict)


class IncidentUpdate(BaseModel):
    status: Optional[str] = None  # open, investigating, resolved
    severity: Optional[str] = None
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None


# Alerts
class AlertRuleCreate(BaseModel):
    project_id: Optional[str] = None
    name: str = Field(min_length=2, max_length=150)
    metric: str  # p95_latency_ms, error_rate, reliability_score, eval_score, daily_cost
    operator: str = "gt"  # gt, lt, gte, lte
    threshold: float
    severity: str = "medium"
    is_active: bool = True


class AlertUpdate(BaseModel):
    status: str  # active, acknowledged, resolved


# Pricing
class PricingUpdate(BaseModel):
    provider: str
    model_identifier: str
    input_cost_per_1k: float = Field(ge=0)
    output_cost_per_1k: float = Field(ge=0)
    notes: str = "Updated by admin"


# Demo
class DemoScenarioRequest(BaseModel):
    scenario: str  # normal, slow_latency, api_failures, quality_degradation, version_change, cost_spike
