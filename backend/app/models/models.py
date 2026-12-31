import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def gen_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=gen_id)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_admin = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    memberships = relationship("OrganizationMember", back_populates="user", cascade="all, delete-orphan")


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=gen_id)
    name = Column(String(255), nullable=False)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    members = relationship("OrganizationMember", back_populates="organization", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="organization", cascade="all, delete-orphan")


class OrganizationMember(Base):
    __tablename__ = "organization_members"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_org_user"),)

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(50), default="owner", nullable=False)  # owner, admin, member, viewer
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="memberships")


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    status = Column(String(50), default="active", nullable=False)  # active, paused, archived
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="projects")
    models = relationship("ModelEndpoint", back_populates="project", cascade="all, delete-orphan")


class ModelEndpoint(Base):
    __tablename__ = "model_endpoints"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    provider = Column(String(100), nullable=False)  # synthetic, openai, anthropic, google, custom_http
    model_identifier = Column(String(255), nullable=False)
    environment = Column(String(50), default="development", nullable=False)  # development, staging, production
    endpoint_url = Column(String(512), nullable=True)
    reported_version = Column(String(100), default="1.0.0", nullable=False)
    monitoring_status = Column(String(50), default="active", nullable=False)  # active, paused
    is_synthetic = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project = relationship("Project", back_populates="models")
    requests = relationship("ModelRequest", back_populates="model", cascade="all, delete-orphan")


class ModelRequest(Base):
    __tablename__ = "model_requests"
    __table_args__ = (
        Index("ix_model_requests_org_ts", "organization_id", "timestamp"),
        Index("ix_model_requests_model_ts", "model_id", "timestamp"),
    )

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id = Column(String(36), ForeignKey("model_endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    request_id = Column(String(120), nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    status = Column(String(30), default="success", nullable=False)  # success, error, timeout, rate_limit
    status_code = Column(Integer, default=200, nullable=False)
    latency_ms = Column(Float, nullable=False)
    input_tokens = Column(Integer, default=0, nullable=False)
    output_tokens = Column(Integer, default=0, nullable=False)
    estimated_cost = Column(Float, default=0.0, nullable=False)
    cost_status = Column(String(30), default="estimated", nullable=False)  # estimated, unavailable
    reported_model_version = Column(String(100), nullable=True)
    error_category = Column(String(100), nullable=True)
    evaluation_status = Column(String(50), default="not_evaluated", nullable=False)
    is_synthetic = Column(Boolean, default=True, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)

    model = relationship("ModelEndpoint", back_populates="requests")


class EvaluationDataset(Base):
    __tablename__ = "evaluation_datasets"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    is_synthetic = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    cases = relationship("EvaluationCase", back_populates="dataset", cascade="all, delete-orphan")


class EvaluationCase(Base):
    __tablename__ = "evaluation_cases"

    id = Column(String(36), primary_key=True, default=gen_id)
    dataset_id = Column(String(36), ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    expected_answer = Column(Text, nullable=True)
    required_keywords = Column(JSON, default=list, nullable=False)
    min_length = Column(Integer, default=1, nullable=False)
    max_length = Column(Integer, default=2000, nullable=False)
    check_mode = Column(String(50), default="keyword", nullable=False)  # exact, keyword, length
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    dataset = relationship("EvaluationDataset", back_populates="cases")


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id = Column(String(36), ForeignKey("model_endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(String(36), ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    score = Column(Float, nullable=False)  # 0 to 100
    pass_rate = Column(Float, nullable=False)  # 0 to 100
    total_cases = Column(Integer, nullable=False)
    passed_cases = Column(Integer, nullable=False)
    failed_cases = Column(Integer, nullable=False)
    baseline_score = Column(Float, nullable=True)
    score_delta = Column(Float, nullable=True)
    reported_model_version = Column(String(100), nullable=True)
    is_synthetic = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    results = relationship("EvaluationResult", back_populates="run", cascade="all, delete-orphan")


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(String(36), primary_key=True, default=gen_id)
    run_id = Column(String(36), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(String(36), ForeignKey("evaluation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    actual_output = Column(Text, nullable=False)
    passed = Column(Boolean, nullable=False)
    score = Column(Float, nullable=False)
    check_details = Column(JSON, default=dict, nullable=False)
    human_review_status = Column(String(50), default="pending", nullable=False)  # pending, approved, rejected
    latency_ms = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("EvaluationRun", back_populates="results")


class ModelBaseline(Base):
    __tablename__ = "model_baselines"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id = Column(String(36), ForeignKey("model_endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_name = Column(String(100), nullable=False)  # latency_avg_ms, error_rate, eval_score, reported_version
    baseline_value = Column(String(255), nullable=False)
    current_value = Column(String(255), nullable=True)
    difference = Column(String(255), nullable=True)
    drift_detected = Column(Boolean, default=False, nullable=False)
    severity = Column(String(30), default="info", nullable=False)  # info, low, medium, high, critical
    evidence = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id = Column(String(36), ForeignKey("model_endpoints.id", ondelete="SET NULL"), nullable=True, index=True)
    incident_type = Column(String(100), nullable=False)
    severity = Column(String(30), default="medium", nullable=False)  # low, medium, high, critical
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    evidence = Column(JSON, default=dict, nullable=False)
    status = Column(String(30), default="open", nullable=False)  # open, investigating, resolved
    assigned_to = Column(String(255), nullable=True)
    resolution_notes = Column(Text, default="", nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    metric = Column(String(100), nullable=False)  # p95_latency_ms, error_rate, reliability_score, eval_score, daily_cost
    operator = Column(String(10), default="gt", nullable=False)  # gt, lt, gte, lte
    threshold = Column(Float, nullable=False)
    severity = Column(String(30), default="medium", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_id = Column(String(36), ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    model_id = Column(String(36), ForeignKey("model_endpoints.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(30), default="medium", nullable=False)
    metric_value = Column(Float, nullable=True)
    threshold_value = Column(Float, nullable=True)
    status = Column(String(30), default="active", nullable=False)  # active, acknowledged, resolved
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(String(36), primary_key=True, default=gen_id)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_num = Column(Integer, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    actor_id = Column(String(36), nullable=True)
    actor_email = Column(String(255), default="system", nullable=False)
    action = Column(String(120), nullable=False, index=True)
    entity_type = Column(String(100), nullable=False)
    entity_id = Column(String(100), nullable=True)
    metadata_json = Column(JSON, default=dict, nullable=False)
    previous_hash = Column(String(64), nullable=False)
    current_hash = Column(String(64), nullable=False, index=True)


class ProviderPricing(Base):
    __tablename__ = "provider_pricing"
    __table_args__ = (UniqueConstraint("provider", "model_identifier", name="uq_provider_model_price"),)

    id = Column(String(36), primary_key=True, default=gen_id)
    provider = Column(String(100), nullable=False, index=True)
    model_identifier = Column(String(255), nullable=False, index=True)
    input_cost_per_1k = Column(Float, nullable=False)  # USD per 1,000 input tokens
    output_cost_per_1k = Column(Float, nullable=False)  # USD per 1,000 output tokens
    is_configurable_estimate = Column(Boolean, default=True, nullable=False)
    notes = Column(String(255), default="User-configurable estimate", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
