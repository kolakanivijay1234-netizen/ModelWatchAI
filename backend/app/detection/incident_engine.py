from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.models import Alert, AlertRule, Incident, ModelEndpoint
from app.monitoring.metrics_service import calculate_metrics


def create_incident_if_new(
    db: Session,
    organization_id: str,
    project_id: str,
    model_id: Optional[str],
    incident_type: str,
    severity: str,
    title: str,
    description: str,
    evidence: Dict,
) -> Optional[Incident]:
    existing = (
        db.query(Incident)
        .filter(
            Incident.organization_id == organization_id,
            Incident.project_id == project_id,
            Incident.incident_type == incident_type,
            Incident.status != "resolved",
        )
        .first()
    )
    if existing:
        existing.evidence = evidence
        existing.severity = severity
        db.commit()
        return existing

    inc = Incident(
        organization_id=organization_id,
        project_id=project_id,
        model_id=model_id,
        incident_type=incident_type,
        severity=severity,
        title=title,
        description=description,
        evidence=evidence,
        status="open",
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return inc


def evaluate_alert_rules(
    db: Session,
    organization_id: str,
    project_id: Optional[str] = None,
    model_id: Optional[str] = None,
) -> List[Alert]:
    metrics = calculate_metrics(db, organization_id, project_id=project_id, model_id=model_id)
    metric_map = {
        "p95_latency_ms": metrics["p95_latency_ms"],
        "error_rate": metrics["error_rate"],
        "reliability_score": metrics["reliability"]["overall_score"],
        "eval_score": metrics["latest_eval_score"] if metrics["latest_eval_score"] is not None else 100.0,
        "daily_cost": metrics["estimated_total_cost"],
    }

    rules = (
        db.query(AlertRule)
        .filter(AlertRule.organization_id == organization_id, AlertRule.is_active == True)
        .all()
    )
    triggered: List[Alert] = []
    for rule in rules:
        if rule.project_id and project_id and rule.project_id != project_id:
            continue
        val = metric_map.get(rule.metric)
        if val is None:
            continue
        is_hit = (
            (rule.operator == "gt" and val > rule.threshold)
            or (rule.operator == "gte" and val >= rule.threshold)
            or (rule.operator == "lt" and val < rule.threshold)
            or (rule.operator == "lte" and val <= rule.threshold)
        )
        if is_hit:
            alert = Alert(
                organization_id=organization_id,
                rule_id=rule.id,
                project_id=project_id or rule.project_id,
                model_id=model_id,
                title=f"Rule triggered: {rule.name}",
                message=f"{rule.metric} is {val:.2f} (threshold {rule.operator} {rule.threshold:.2f}).",
                severity=rule.severity,
                metric_value=val,
                threshold_value=rule.threshold,
                status="active",
            )
            db.add(alert)
            triggered.append(alert)

            target_project_id = project_id or rule.project_id
            if target_project_id:
                create_incident_if_new(
                    db=db,
                    organization_id=organization_id,
                    project_id=target_project_id,
                    model_id=model_id,
                    incident_type=rule.metric,
                    severity=rule.severity,
                    title=f"{rule.name} ({val:.2f})",
                    description=f"Automated threshold violation detected for {rule.metric}.",
                    evidence={"metric": rule.metric, "value": val, "threshold": rule.threshold},
                )
    if triggered:
        db.commit()
    return triggered


def detect_version_change(
    db: Session,
    model: ModelEndpoint,
    reported_version: str,
) -> Optional[Incident]:
    if reported_version and reported_version != model.reported_version:
        old_ver = model.reported_version
        model.reported_version = reported_version
        db.commit()
        return create_incident_if_new(
            db=db,
            organization_id=model.organization_id,
            project_id=model.project_id,
            model_id=model.id,
            incident_type="version_change",
            severity="medium",
            title=f"Reported model version changed: {old_ver} -> {reported_version}",
            description=(
                f"Model '{model.name}' reported a new exposed version '{reported_version}' "
                f"(previously '{old_ver}'). Verify benchmark scores."
            ),
            evidence={"previous_version": old_ver, "new_version": reported_version},
        )
    return None
