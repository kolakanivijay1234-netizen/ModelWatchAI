import re
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import AuthContext, get_current_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.detection.incident_engine import detect_version_change, evaluate_alert_rules
from app.evaluation.eval_engine import run_evaluation
from app.models.models import (
    Alert,
    AlertRule,
    AuditEvent,
    EvaluationCase,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
    Incident,
    ModelBaseline,
    ModelEndpoint,
    ModelRequest,
    Organization,
    OrganizationMember,
    Project,
    ProviderPricing,
    User,
)
from app.monitoring.metrics_service import calculate_metrics
from app.schemas.schemas import (
    AlertRuleCreate,
    AlertUpdate,
    DemoScenarioRequest,
    EvalDatasetCreate,
    EvalRunRequest,
    IncidentCreate,
    IncidentUpdate,
    LoginRequest,
    ModelCreate,
    ModelUpdate,
    MonitorRequestIn,
    PricingUpdate,
    ProjectCreate,
    ProjectUpdate,
    RegisterRequest,
)
from app.services.audit_service import record_audit_event, verify_audit_chain
from app.services.cost_service import ensure_default_pricing, estimate_cost
from app.services.demo_service import ensure_demo_workspace, run_demo_scenario

router = APIRouter(prefix="/api/v1")


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def _serialize_project(p: Project, db: Session):
    model_count = db.query(ModelEndpoint).filter(ModelEndpoint.project_id == p.id).count()
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "status": p.status,
        "is_demo": p.is_demo,
        "model_count": model_count,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _serialize_model(m: ModelEndpoint):
    return {
        "id": m.id,
        "project_id": m.project_id,
        "name": m.name,
        "provider": m.provider,
        "model_identifier": m.model_identifier,
        "environment": m.environment,
        "endpoint_url": m.endpoint_url,
        "reported_version": m.reported_version,
        "monitoring_status": m.monitoring_status,
        "is_synthetic": m.is_synthetic,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


# ---------------- AUTH ----------------
@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email is already registered.")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_admin=True,
    )
    db.add(user)
    db.flush()

    org_name = payload.organization_name or f"{user.full_name}'s Workspace"
    org = Organization(name=org_name, slug=_slugify(org_name))
    db.add(org)
    db.flush()

    member = OrganizationMember(organization_id=org.id, user_id=user.id, role="owner")
    db.add(member)
    db.commit()
    db.refresh(user)
    db.refresh(org)

    ensure_default_pricing(db)
    ensure_demo_workspace(db, org.id, user.email)
    record_audit_event(
        db, org.id, "auth.register", "user", user.id, actor_id=user.id, actor_email=user.email,
        metadata={"organization": org.name},
    )

    token = create_access_token({"sub": user.id, "org_id": org.id, "role": "owner"})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "role": "owner"},
    }


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="User does not belong to any organization.")
    org = db.query(Organization).filter(Organization.id == membership.organization_id).first()

    record_audit_event(
        db, org.id, "auth.login", "user", user.id, actor_id=user.id, actor_email=user.email
    )

    token = create_access_token({"sub": user.id, "org_id": org.id, "role": membership.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "role": membership.role},
    }


@router.get("/auth/me")
def get_me(auth: AuthContext = Depends(get_current_auth)):
    return {
        "user": {"id": auth.user.id, "email": auth.user.email, "full_name": auth.user.full_name},
        "organization": {
            "id": auth.organization.id,
            "name": auth.organization.name,
            "slug": auth.organization.slug,
            "role": auth.role,
        },
    }


# ---------------- PROJECTS ----------------
@router.get("/projects")
def list_projects(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    items = (
        db.query(Project)
        .filter(Project.organization_id == auth.organization.id)
        .order_by(Project.created_at.desc())
        .all()
    )
    return [_serialize_project(p, db) for p in items]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    project = Project(
        organization_id=auth.organization.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        status=payload.status,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    record_audit_event(
        db, auth.organization.id, "project.created", "project", project.id,
        actor_id=auth.user.id, actor_email=auth.user.email, metadata={"name": project.name},
    )
    return _serialize_project(project, db)


@router.get("/projects/{project_id}")
def get_project(project_id: str, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    p = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == auth.organization.id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return _serialize_project(p, db)


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    p = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == auth.organization.id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if payload.name is not None:
        p.name = payload.name.strip()
    if payload.description is not None:
        p.description = payload.description.strip()
    if payload.status is not None:
        p.status = payload.status
    db.commit()
    db.refresh(p)
    record_audit_event(
        db, auth.organization.id, "project.updated", "project", p.id,
        actor_id=auth.user.id, actor_email=auth.user.email, metadata={"name": p.name, "status": p.status},
    )
    return _serialize_project(p, db)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    p = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == auth.organization.id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    name = p.name
    db.delete(p)
    db.commit()
    record_audit_event(
        db, auth.organization.id, "project.deleted", "project", project_id,
        actor_id=auth.user.id, actor_email=auth.user.email, metadata={"name": name},
    )


# ---------------- MODELS ----------------
@router.get("/models")
def list_models(
    project_id: Optional[str] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    q = db.query(ModelEndpoint).filter(ModelEndpoint.organization_id == auth.organization.id)
    if project_id:
        q = q.filter(ModelEndpoint.project_id == project_id)
    return [_serialize_model(m) for m in q.order_by(ModelEndpoint.created_at.desc()).all()]


@router.post("/models", status_code=status.HTTP_201_CREATED)
def create_model(
    payload: ModelCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    proj = (
        db.query(Project)
        .filter(Project.id == payload.project_id, Project.organization_id == auth.organization.id)
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    m = ModelEndpoint(
        organization_id=auth.organization.id,
        project_id=proj.id,
        name=payload.name.strip(),
        provider=payload.provider.strip(),
        model_identifier=payload.model_identifier.strip(),
        environment=payload.environment,
        endpoint_url=payload.endpoint_url,
        reported_version=payload.reported_version,
        monitoring_status=payload.monitoring_status,
        is_synthetic=payload.is_synthetic,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    record_audit_event(
        db, auth.organization.id, "model.registered", "model_endpoint", m.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
        metadata={"name": m.name, "provider": m.provider, "version": m.reported_version},
    )
    return _serialize_model(m)


@router.get("/models/{model_id}")
def get_model(model_id: str, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    m = (
        db.query(ModelEndpoint)
        .filter(ModelEndpoint.id == model_id, ModelEndpoint.organization_id == auth.organization.id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")
    return _serialize_model(m)


@router.patch("/models/{model_id}")
def update_model(
    model_id: str,
    payload: ModelUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    m = (
        db.query(ModelEndpoint)
        .filter(ModelEndpoint.id == model_id, ModelEndpoint.organization_id == auth.organization.id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")
    if payload.name is not None:
        m.name = payload.name.strip()
    if payload.environment is not None:
        m.environment = payload.environment
    if payload.endpoint_url is not None:
        m.endpoint_url = payload.endpoint_url
    if payload.monitoring_status is not None:
        m.monitoring_status = payload.monitoring_status
    if payload.reported_version is not None and payload.reported_version != m.reported_version:
        detect_version_change(db, m, payload.reported_version)
    db.commit()
    db.refresh(m)
    record_audit_event(
        db, auth.organization.id, "model.updated", "model_endpoint", m.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
    )
    return _serialize_model(m)


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_model(model_id: str, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    m = (
        db.query(ModelEndpoint)
        .filter(ModelEndpoint.id == model_id, ModelEndpoint.organization_id == auth.organization.id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")
    db.delete(m)
    db.commit()
    record_audit_event(
        db, auth.organization.id, "model.deleted", "model_endpoint", model_id,
        actor_id=auth.user.id, actor_email=auth.user.email,
    )


# ---------------- MONITORING ----------------
@router.post("/monitor/requests", status_code=status.HTTP_201_CREATED)
def ingest_request(
    payload: MonitorRequestIn,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    model = (
        db.query(ModelEndpoint)
        .filter(
            ModelEndpoint.id == payload.model_id,
            ModelEndpoint.project_id == payload.project_id,
            ModelEndpoint.organization_id == auth.organization.id,
        )
        .first()
    )
    if not model:
        raise HTTPException(status_code=404, detail="Model endpoint not found in this project.")

    cost, cost_status = estimate_cost(
        db, model.provider, model.model_identifier, payload.input_tokens, payload.output_tokens
    )
    reported_ver = payload.reported_model_version or model.reported_version

    req = ModelRequest(
        organization_id=auth.organization.id,
        project_id=payload.project_id,
        model_id=model.id,
        request_id=payload.request_id or f"req-{uuid.uuid4().hex[:10]}",
        status=payload.status,
        status_code=payload.status_code,
        latency_ms=payload.latency_ms,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        estimated_cost=cost,
        cost_status=cost_status,
        reported_model_version=reported_ver,
        error_category=payload.error_category,
        is_synthetic=payload.is_synthetic or model.is_synthetic,
        metadata_json=payload.metadata,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    if payload.reported_model_version and payload.reported_model_version != model.reported_version:
        detect_version_change(db, model, payload.reported_model_version)
    evaluate_alert_rules(db, auth.organization.id, payload.project_id, model.id)

    return {
        "id": req.id,
        "request_id": req.request_id,
        "estimated_cost": req.estimated_cost,
        "cost_status": req.cost_status,
        "status": req.status,
        "latency_ms": req.latency_ms,
        "timestamp": req.timestamp.isoformat(),
    }


@router.get("/monitor/requests")
def list_requests(
    project_id: Optional[str] = None,
    model_id: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    q = db.query(ModelRequest).filter(ModelRequest.organization_id == auth.organization.id)
    if project_id:
        q = q.filter(ModelRequest.project_id == project_id)
    if model_id:
        q = q.filter(ModelRequest.model_id == model_id)
    if status_filter:
        q = q.filter(ModelRequest.status == status_filter)
    rows = q.order_by(ModelRequest.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "request_id": r.request_id,
            "project_id": r.project_id,
            "model_id": r.model_id,
            "timestamp": r.timestamp.isoformat(),
            "status": r.status,
            "status_code": r.status_code,
            "latency_ms": r.latency_ms,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "estimated_cost": r.estimated_cost,
            "cost_status": r.cost_status,
            "reported_model_version": r.reported_model_version,
            "error_category": r.error_category,
            "is_synthetic": r.is_synthetic,
        }
        for r in rows
    ]


@router.get("/monitor/metrics")
def get_metrics(
    project_id: Optional[str] = None,
    model_id: Optional[str] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return calculate_metrics(db, auth.organization.id, project_id=project_id, model_id=model_id)


@router.get("/monitor/summary")
def get_summary(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    metrics = calculate_metrics(db, auth.organization.id)
    recent_requests = (
        db.query(ModelRequest)
        .filter(ModelRequest.organization_id == auth.organization.id)
        .order_by(ModelRequest.timestamp.asc())
        .limit(40)
        .all()
    )
    timeline = [
        {
            "time": r.timestamp.strftime("%H:%M:%S"),
            "latency_ms": r.latency_ms,
            "cost": r.estimated_cost,
            "tokens": r.input_tokens + r.output_tokens,
            "is_error": 0 if r.status == "success" else 1,
        }
        for r in recent_requests
    ]

    eval_runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.organization_id == auth.organization.id)
        .order_by(EvaluationRun.created_at.asc())
        .limit(20)
        .all()
    )
    quality_trend = [
        {"time": e.created_at.strftime("%H:%M:%S"), "score": e.score, "pass_rate": e.pass_rate}
        for e in eval_runs
    ]

    recent_alerts = (
        db.query(Alert)
        .filter(Alert.organization_id == auth.organization.id)
        .order_by(Alert.created_at.desc())
        .limit(5)
        .all()
    )
    recent_audit = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == auth.organization.id)
        .order_by(AuditEvent.sequence_num.desc())
        .limit(6)
        .all()
    )

    return {
        "metrics": metrics,
        "timeline": timeline,
        "quality_trend": quality_trend,
        "recent_alerts": [
            {
                "id": a.id, "title": a.title, "severity": a.severity,
                "status": a.status, "created_at": a.created_at.isoformat(),
            }
            for a in recent_alerts
        ],
        "recent_activity": [
            {
                "id": e.id, "action": e.action, "actor_email": e.actor_email,
                "entity_type": e.entity_type, "timestamp": e.timestamp.isoformat(),
            }
            for e in recent_audit
        ],
    }


# ---------------- EVALUATIONS & DRIFT ----------------
@router.get("/evaluations/datasets")
def list_datasets(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    items = (
        db.query(EvaluationDataset)
        .filter(EvaluationDataset.organization_id == auth.organization.id)
        .order_by(EvaluationDataset.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "project_id": d.project_id,
            "name": d.name,
            "description": d.description,
            "is_synthetic": d.is_synthetic,
            "case_count": len(d.cases),
            "created_at": d.created_at.isoformat(),
        }
        for d in items
    ]


@router.post("/evaluations/datasets", status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: EvalDatasetCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    proj = (
        db.query(Project)
        .filter(Project.id == payload.project_id, Project.organization_id == auth.organization.id)
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    ds = EvaluationDataset(
        organization_id=auth.organization.id,
        project_id=proj.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        is_synthetic=payload.is_synthetic,
    )
    db.add(ds)
    db.flush()
    for c in payload.cases:
        db.add(
            EvaluationCase(
                dataset_id=ds.id,
                prompt=c.prompt,
                expected_answer=c.expected_answer,
                required_keywords=c.required_keywords,
                min_length=c.min_length,
                max_length=c.max_length,
                check_mode=c.check_mode,
            )
        )
    db.commit()
    db.refresh(ds)
    record_audit_event(
        db, auth.organization.id, "evaluation.dataset_created", "evaluation_dataset", ds.id,
        actor_id=auth.user.id, actor_email=auth.user.email, metadata={"name": ds.name},
    )
    return {"id": ds.id, "name": ds.name, "case_count": len(payload.cases)}


@router.post("/evaluations/run", status_code=status.HTTP_201_CREATED)
def trigger_evaluation(
    payload: EvalRunRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    model = (
        db.query(ModelEndpoint)
        .filter(ModelEndpoint.id == payload.model_id, ModelEndpoint.organization_id == auth.organization.id)
        .first()
    )
    ds = (
        db.query(EvaluationDataset)
        .filter(EvaluationDataset.id == payload.dataset_id, EvaluationDataset.organization_id == auth.organization.id)
        .first()
    )
    if not model or not ds:
        raise HTTPException(status_code=404, detail="Model or dataset not found")

    run = run_evaluation(db, auth.organization.id, model, ds, quality_mode=payload.quality_mode)
    evaluate_alert_rules(db, auth.organization.id, model.project_id, model.id)
    record_audit_event(
        db, auth.organization.id, "evaluation.run_completed", "evaluation_run", run.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
        metadata={"model": model.name, "score": run.score, "pass_rate": run.pass_rate},
    )
    return {
        "id": run.id,
        "model_id": run.model_id,
        "dataset_id": run.dataset_id,
        "score": run.score,
        "pass_rate": run.pass_rate,
        "total_cases": run.total_cases,
        "passed_cases": run.passed_cases,
        "failed_cases": run.failed_cases,
        "baseline_score": run.baseline_score,
        "score_delta": run.score_delta,
        "created_at": run.created_at.isoformat(),
    }


@router.get("/evaluations")
def list_evaluations(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.organization_id == auth.organization.id)
        .order_by(EvaluationRun.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "model_id": r.model_id,
            "dataset_id": r.dataset_id,
            "score": r.score,
            "pass_rate": r.pass_rate,
            "total_cases": r.total_cases,
            "passed_cases": r.passed_cases,
            "failed_cases": r.failed_cases,
            "baseline_score": r.baseline_score,
            "score_delta": r.score_delta,
            "reported_model_version": r.reported_model_version,
            "is_synthetic": r.is_synthetic,
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]


@router.get("/evaluations/{evaluation_id}")
def get_evaluation_detail(
    evaluation_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.id == evaluation_id, EvaluationRun.organization_id == auth.organization.id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    results = db.query(EvaluationResult).filter(EvaluationResult.run_id == run.id).all()
    return {
        "id": run.id,
        "score": run.score,
        "pass_rate": run.pass_rate,
        "total_cases": run.total_cases,
        "passed_cases": run.passed_cases,
        "failed_cases": run.failed_cases,
        "baseline_score": run.baseline_score,
        "score_delta": run.score_delta,
        "created_at": run.created_at.isoformat(),
        "results": [
            {
                "id": res.id,
                "case_id": res.case_id,
                "actual_output": res.actual_output,
                "passed": res.passed,
                "score": res.score,
                "check_details": res.check_details,
                "human_review_status": res.human_review_status,
                "latency_ms": res.latency_ms,
            }
            for res in results
        ],
    }


@router.get("/baselines")
def list_baselines(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    rows = (
        db.query(ModelBaseline)
        .filter(ModelBaseline.organization_id == auth.organization.id)
        .order_by(ModelBaseline.updated_at.desc())
        .all()
    )
    return [
        {
            "id": b.id,
            "model_id": b.model_id,
            "metric_name": b.metric_name,
            "baseline_value": b.baseline_value,
            "current_value": b.current_value,
            "difference": b.difference,
            "drift_detected": b.drift_detected,
            "severity": b.severity,
            "evidence": b.evidence,
            "updated_at": b.updated_at.isoformat(),
        }
        for b in rows
    ]


# ---------------- INCIDENTS ----------------
@router.get("/incidents")
def list_incidents(
    severity: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    q = db.query(Incident).filter(Incident.organization_id == auth.organization.id)
    if severity:
        q = q.filter(Incident.severity == severity)
    if status_filter:
        q = q.filter(Incident.status == status_filter)
    rows = q.order_by(Incident.detected_at.desc()).all()
    return [
        {
            "id": i.id,
            "project_id": i.project_id,
            "model_id": i.model_id,
            "incident_type": i.incident_type,
            "severity": i.severity,
            "title": i.title,
            "description": i.description,
            "evidence": i.evidence,
            "status": i.status,
            "assigned_to": i.assigned_to,
            "resolution_notes": i.resolution_notes,
            "detected_at": i.detected_at.isoformat(),
            "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
        }
        for i in rows
    ]


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    inc = Incident(
        organization_id=auth.organization.id,
        project_id=payload.project_id,
        model_id=payload.model_id,
        incident_type=payload.incident_type,
        severity=payload.severity,
        title=payload.title,
        description=payload.description,
        evidence=payload.evidence,
        status="open",
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)
    record_audit_event(
        db, auth.organization.id, "incident.created", "incident", inc.id,
        actor_id=auth.user.id, actor_email=auth.user.email, metadata={"title": inc.title, "severity": inc.severity},
    )
    return {"id": inc.id, "title": inc.title, "status": inc.status, "severity": inc.severity}


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: str,
    payload: IncidentUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    inc = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == auth.organization.id)
        .first()
    )
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    if payload.status is not None:
        inc.status = payload.status
        if payload.status == "resolved":
            inc.resolved_at = datetime.now(timezone.utc)
    if payload.severity is not None:
        inc.severity = payload.severity
    if payload.assigned_to is not None:
        inc.assigned_to = payload.assigned_to
    if payload.resolution_notes is not None:
        inc.resolution_notes = payload.resolution_notes
    db.commit()
    db.refresh(inc)
    record_audit_event(
        db, auth.organization.id, "incident.updated", "incident", inc.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
        metadata={"status": inc.status, "assigned_to": inc.assigned_to},
    )
    return {"id": inc.id, "status": inc.status, "resolution_notes": inc.resolution_notes}


# ---------------- ALERTS ----------------
@router.get("/alerts")
def list_alerts(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    alerts = (
        db.query(Alert)
        .filter(Alert.organization_id == auth.organization.id)
        .order_by(Alert.created_at.desc())
        .limit(100)
        .all()
    )
    rules = (
        db.query(AlertRule)
        .filter(AlertRule.organization_id == auth.organization.id)
        .order_by(AlertRule.created_at.desc())
        .all()
    )
    return {
        "alerts": [
            {
                "id": a.id,
                "rule_id": a.rule_id,
                "project_id": a.project_id,
                "model_id": a.model_id,
                "title": a.title,
                "message": a.message,
                "severity": a.severity,
                "metric_value": a.metric_value,
                "threshold_value": a.threshold_value,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
        "rules": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "name": r.name,
                "metric": r.metric,
                "operator": r.operator,
                "threshold": r.threshold,
                "severity": r.severity,
                "is_active": r.is_active,
            }
            for r in rules
        ],
    }


@router.post("/alerts/rules", status_code=status.HTTP_201_CREATED)
def create_alert_rule(
    payload: AlertRuleCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    rule = AlertRule(
        organization_id=auth.organization.id,
        project_id=payload.project_id,
        name=payload.name.strip(),
        metric=payload.metric,
        operator=payload.operator,
        threshold=payload.threshold,
        severity=payload.severity,
        is_active=payload.is_active,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    record_audit_event(
        db, auth.organization.id, "alert_rule.created", "alert_rule", rule.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
        metadata={"name": rule.name, "metric": rule.metric, "threshold": rule.threshold},
    )
    return {"id": rule.id, "name": rule.name, "metric": rule.metric, "threshold": rule.threshold}


@router.patch("/alerts/{alert_id}")
def update_alert(
    alert_id: str,
    payload: AlertUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    a = (
        db.query(Alert)
        .filter(Alert.id == alert_id, Alert.organization_id == auth.organization.id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found")
    a.status = payload.status
    db.commit()
    return {"id": a.id, "status": a.status}


# ---------------- PRICING / COST ----------------
@router.get("/pricing")
def list_pricing(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    ensure_default_pricing(db)
    rows = db.query(ProviderPricing).order_by(ProviderPricing.provider.asc()).all()
    return [
        {
            "id": p.id,
            "provider": p.provider,
            "model_identifier": p.model_identifier,
            "input_cost_per_1k": p.input_cost_per_1k,
            "output_cost_per_1k": p.output_cost_per_1k,
            "is_configurable_estimate": p.is_configurable_estimate,
            "notes": p.notes,
        }
        for p in rows
    ]


@router.put("/pricing")
def upsert_pricing(
    payload: PricingUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    row = (
        db.query(ProviderPricing)
        .filter(
            ProviderPricing.provider == payload.provider,
            ProviderPricing.model_identifier == payload.model_identifier,
        )
        .first()
    )
    if not row:
        row = ProviderPricing(
            provider=payload.provider,
            model_identifier=payload.model_identifier,
            input_cost_per_1k=payload.input_cost_per_1k,
            output_cost_per_1k=payload.output_cost_per_1k,
            notes=payload.notes,
        )
        db.add(row)
    else:
        row.input_cost_per_1k = payload.input_cost_per_1k
        row.output_cost_per_1k = payload.output_cost_per_1k
        row.notes = payload.notes
    db.commit()
    record_audit_event(
        db, auth.organization.id, "pricing.updated", "provider_pricing", row.id,
        actor_id=auth.user.id, actor_email=auth.user.email,
        metadata={"provider": row.provider, "model": row.model_identifier},
    )
    return {"id": row.id, "provider": row.provider, "model_identifier": row.model_identifier}


# ---------------- AUDIT LOGS ----------------
@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == auth.organization.id)
        .order_by(AuditEvent.sequence_num.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": e.id,
            "sequence_num": e.sequence_num,
            "timestamp": e.timestamp.isoformat(),
            "actor_email": e.actor_email,
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "metadata": e.metadata_json,
            "previous_hash": e.previous_hash,
            "current_hash": e.current_hash,
        }
        for e in rows
    ]


@router.post("/audit-logs/verify")
def verify_audit_logs(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    return verify_audit_chain(db, auth.organization.id)


# ---------------- DEMO SCENARIOS ----------------
@router.post("/demo/run")
def run_demo(
    payload: DemoScenarioRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    try:
        return run_demo_scenario(db, auth.organization.id, payload.scenario, auth.user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
