import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
from sqlalchemy.orm import Session
from app.detection.incident_engine import detect_version_change, evaluate_alert_rules
from app.evaluation.eval_engine import run_evaluation
from app.models.models import (
    AlertRule,
    EvaluationCase,
    EvaluationDataset,
    ModelEndpoint,
    ModelRequest,
    Project,
)
from app.services.audit_service import record_audit_event
from app.services.cost_service import ensure_default_pricing, estimate_cost


def ensure_demo_workspace(db: Session, organization_id: str, actor_email: str) -> Dict[str, Any]:
    ensure_default_pricing(db)

    project = (
        db.query(Project)
        .filter(Project.organization_id == organization_id, Project.name == "Customer Support AI (Demo)")
        .first()
    )
    if not project:
        project = Project(
            organization_id=organization_id,
            name="Customer Support AI (Demo)",
            description="Synthetic demonstration project monitoring a customer-support LLM.",
            status="active",
            is_demo=True,
        )
        db.add(project)
        db.commit()
        db.refresh(project)
        record_audit_event(
            db, organization_id, "project.created", "project", project.id, actor_email=actor_email,
            metadata={"name": project.name, "is_demo": True},
        )

    model = (
        db.query(ModelEndpoint)
        .filter(ModelEndpoint.organization_id == organization_id, ModelEndpoint.project_id == project.id)
        .first()
    )
    if not model:
        model = ModelEndpoint(
            organization_id=organization_id,
            project_id=project.id,
            name="Support Assistant Primary",
            provider="synthetic",
            model_identifier="support-llm-v1",
            environment="production",
            reported_version="1.0.0",
            monitoring_status="active",
            is_synthetic=True,
        )
        db.add(model)
        db.commit()
        db.refresh(model)
        record_audit_event(
            db, organization_id, "model.registered", "model_endpoint", model.id, actor_email=actor_email,
            metadata={"name": model.name, "version": model.reported_version},
        )

    # Default alert rules
    if db.query(AlertRule).filter(AlertRule.organization_id == organization_id).count() == 0:
        default_rules = [
            AlertRule(
                organization_id=organization_id, project_id=project.id,
                name="High P95 Latency (>1200ms)", metric="p95_latency_ms", operator="gt", threshold=1200.0, severity="high"
            ),
            AlertRule(
                organization_id=organization_id, project_id=project.id,
                name="Elevated Error Rate (>5%)", metric="error_rate", operator="gt", threshold=5.0, severity="critical"
            ),
            AlertRule(
                organization_id=organization_id, project_id=project.id,
                name="Low Evaluation Score (<80)", metric="eval_score", operator="lt", threshold=80.0, severity="high"
            ),
            AlertRule(
                organization_id=organization_id, project_id=project.id,
                name="Daily Cost Budget Exceeded (>$0.50)", metric="daily_cost", operator="gt", threshold=0.50, severity="medium"
            ),
        ]
        db.add_all(default_rules)
        db.commit()

    dataset = (
        db.query(EvaluationDataset)
        .filter(EvaluationDataset.organization_id == organization_id, EvaluationDataset.project_id == project.id)
        .first()
    )
    if not dataset:
        dataset = EvaluationDataset(
            organization_id=organization_id,
            project_id=project.id,
            name="Support Policy Benchmark (Synthetic)",
            description="Controlled prompts checking refund, billing, and password reset answers.",
            is_synthetic=True,
        )
        db.add(dataset)
        db.flush()
        cases = [
            EvaluationCase(
                dataset_id=dataset.id,
                prompt="What is the standard refund window?",
                expected_answer="Our standard refund window is 30 days from the date of purchase with receipt.",
                required_keywords=["30 days", "refund", "purchase"],
                check_mode="keyword",
            ),
            EvaluationCase(
                dataset_id=dataset.id,
                prompt="How do I reset my account password?",
                expected_answer="Click Forgot Password on the login page to receive a secure reset link by email.",
                required_keywords=["forgot password", "reset", "email"],
                check_mode="keyword",
            ),
            EvaluationCase(
                dataset_id=dataset.id,
                prompt="What are your support hours?",
                expected_answer="Customer support is available Monday through Friday from 9 AM to 6 PM.",
                required_keywords=["support", "monday", "friday"],
                check_mode="keyword",
            ),
            EvaluationCase(
                dataset_id=dataset.id,
                prompt="Can I cancel my subscription anytime?",
                expected_answer="Yes, you can cancel your subscription anytime from Billing Settings with no penalty.",
                required_keywords=["cancel", "billing", "anytime"],
                check_mode="keyword",
            ),
        ]
        db.add_all(cases)
        db.commit()
        db.refresh(dataset)

    return {"project": project, "model": model, "dataset": dataset}


def run_demo_scenario(
    db: Session,
    organization_id: str,
    scenario: str,
    actor_email: str,
) -> Dict[str, Any]:
    ctx = ensure_demo_workspace(db, organization_id, actor_email)
    project: Project = ctx["project"]
    model: ModelEndpoint = ctx["model"]
    dataset: EvaluationDataset = ctx["dataset"]
    now = datetime.now(timezone.utc)

    if scenario == "normal":
        for i in range(12):
            inp = random.randint(120, 240)
            out = random.randint(80, 160)
            cost, cstatus = estimate_cost(db, model.provider, model.model_identifier, inp, out)
            db.add(
                ModelRequest(
                    organization_id=organization_id, project_id=project.id, model_id=model.id,
                    request_id=f"demo-norm-{uuid.uuid4().hex[:8]}",
                    timestamp=now - timedelta(minutes=12 - i),
                    status="success", status_code=200,
                    latency_ms=round(random.uniform(220, 480), 1),
                    input_tokens=inp, output_tokens=out,
                    estimated_cost=cost, cost_status=cstatus,
                    reported_model_version=model.reported_version,
                    evaluation_status="baseline", is_synthetic=True,
                )
            )
        db.commit()
        run_evaluation(db, organization_id, model, dataset, quality_mode="normal")
        record_audit_event(db, organization_id, "demo.scenario.normal", "project", project.id, actor_email=actor_email)
        return {"scenario": scenario, "message": "Recorded 12 normal synthetic requests and baseline evaluation."}

    if scenario == "slow_latency":
        for i in range(8):
            inp, out = 200, 180
            cost, cstatus = estimate_cost(db, model.provider, model.model_identifier, inp, out)
            db.add(
                ModelRequest(
                    organization_id=organization_id, project_id=project.id, model_id=model.id,
                    request_id=f"demo-slow-{uuid.uuid4().hex[:8]}",
                    timestamp=now - timedelta(seconds=60 * (8 - i)),
                    status="success", status_code=200,
                    latency_ms=round(random.uniform(1650, 2900), 1),
                    input_tokens=inp, output_tokens=out,
                    estimated_cost=cost, cost_status=cstatus,
                    reported_model_version=model.reported_version,
                    is_synthetic=True,
                )
            )
        db.commit()
        alerts = evaluate_alert_rules(db, organization_id, project.id, model.id)
        record_audit_event(db, organization_id, "demo.scenario.slow_latency", "model_endpoint", model.id, actor_email=actor_email)
        return {"scenario": scenario, "message": f"Recorded 8 slow requests. Triggered {len(alerts)} alert(s)."}

    if scenario == "api_failures":
        for i in range(6):
            db.add(
                ModelRequest(
                    organization_id=organization_id, project_id=project.id, model_id=model.id,
                    request_id=f"demo-err-{uuid.uuid4().hex[:8]}",
                    timestamp=now - timedelta(seconds=30 * (6 - i)),
                    status="timeout" if i % 2 == 0 else "error",
                    status_code=504 if i % 2 == 0 else 500,
                    latency_ms=round(random.uniform(2500, 5000), 1),
                    input_tokens=150, output_tokens=0,
                    estimated_cost=0.0, cost_status="estimated",
                    reported_model_version=model.reported_version,
                    error_category="upstream_timeout" if i % 2 == 0 else "provider_500",
                    is_synthetic=True,
                )
            )
        db.commit()
        alerts = evaluate_alert_rules(db, organization_id, project.id, model.id)
        record_audit_event(db, organization_id, "demo.scenario.api_failures", "model_endpoint", model.id, actor_email=actor_email)
        return {"scenario": scenario, "message": f"Recorded 6 API failure/timeout requests. Triggered {len(alerts)} alert(s)."}

    if scenario == "quality_degradation":
        eval_run = run_evaluation(db, organization_id, model, dataset, quality_mode="degraded")
        alerts = evaluate_alert_rules(db, organization_id, project.id, model.id)
        record_audit_event(
            db, organization_id, "demo.scenario.quality_degradation", "evaluation_run", eval_run.id,
            actor_email=actor_email, metadata={"score": eval_run.score},
        )
        return {
            "scenario": scenario,
            "message": f"Degraded evaluation completed (score {eval_run.score}/100). Triggered {len(alerts)} alert(s).",
        }

    if scenario == "version_change":
        new_ver = "1.1.0-rc" if model.reported_version == "1.0.0" else "1.0.0"
        inc = detect_version_change(db, model, new_ver)
        record_audit_event(
            db, organization_id, "demo.scenario.version_change", "model_endpoint", model.id,
            actor_email=actor_email, metadata={"new_version": new_ver},
        )
        return {
            "scenario": scenario,
            "message": f"Reported model version updated to {new_ver}. Incident created: {inc.id if inc else 'none'}.",
        }

    if scenario == "cost_spike":
        for i in range(10):
            inp, out = 18000, 12000
            cost, cstatus = estimate_cost(db, model.provider, model.model_identifier, inp, out)
            db.add(
                ModelRequest(
                    organization_id=organization_id, project_id=project.id, model_id=model.id,
                    request_id=f"demo-cost-{uuid.uuid4().hex[:8]}",
                    timestamp=now - timedelta(seconds=15 * (10 - i)),
                    status="success", status_code=200, latency_ms=420.0,
                    input_tokens=inp, output_tokens=out,
                    estimated_cost=cost, cost_status=cstatus,
                    reported_model_version=model.reported_version,
                    is_synthetic=True,
                )
            )
        db.commit()
        alerts = evaluate_alert_rules(db, organization_id, project.id, model.id)
        record_audit_event(db, organization_id, "demo.scenario.cost_spike", "model_endpoint", model.id, actor_email=actor_email)
        return {"scenario": scenario, "message": f"Recorded 10 high-token requests. Triggered {len(alerts)} alert(s)."}

    raise ValueError(f"Unknown scenario: {scenario}")
