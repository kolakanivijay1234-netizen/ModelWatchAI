import math
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.models import EvaluationRun, Incident, ModelRequest


def percentile(sorted_values: List[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_values[int(k)], 2)
    return round(sorted_values[f] * (c - k) + sorted_values[c] * (k - f), 2)


def compute_reliability_score(
    error_rate_pct: float,
    p95_latency_ms: float,
    eval_score: Optional[float],
    latency_target_ms: float = 1200.0,
) -> Dict[str, Any]:
    # Transparent, configurable weighted scoring formula (0-100)
    availability_score = max(0.0, min(100.0, 100.0 - error_rate_pct * 2.0))
    error_score = max(0.0, min(100.0, 100.0 - error_rate_pct * 3.0))

    if p95_latency_ms <= latency_target_ms:
        latency_score = 100.0
    else:
        ratio = (p95_latency_ms - latency_target_ms) / max(latency_target_ms, 1.0)
        latency_score = max(0.0, min(100.0, 100.0 - ratio * 50.0))

    quality_score = eval_score if eval_score is not None else 85.0

    weights = {
        "availability": 0.30,
        "latency": 0.25,
        "error_rate": 0.25,
        "evaluation_quality": 0.20,
    }
    overall = (
        availability_score * weights["availability"]
        + latency_score * weights["latency"]
        + error_score * weights["error_rate"]
        + quality_score * weights["evaluation_quality"]
    )

    reasons = []
    if error_rate_pct > 5:
        reasons.append(f"Elevated error rate ({error_rate_pct:.1f}%) reduced availability and error scores.")
    if p95_latency_ms > latency_target_ms:
        reasons.append(f"P95 latency ({p95_latency_ms:.0f} ms) exceeds target ({latency_target_ms:.0f} ms).")
    if eval_score is not None and eval_score < 80:
        reasons.append(f"Latest evaluation score ({eval_score:.1f}/100) is below the 80-point benchmark.")
    if not reasons:
        reasons.append("All monitored reliability components are within healthy thresholds.")

    return {
        "overall_score": round(overall, 1),
        "components": {
            "availability": round(availability_score, 1),
            "latency": round(latency_score, 1),
            "error_rate": round(error_score, 1),
            "evaluation_quality": round(quality_score, 1),
        },
        "weights": weights,
        "formula": (
            "0.30 * Availability + 0.25 * Latency + 0.25 * Error Rate + 0.20 * Evaluation Quality "
            "(transparent configurable heuristic, not an industry-certified standard)"
        ),
        "reasons": reasons,
    }


def calculate_metrics(
    db: Session,
    organization_id: str,
    project_id: Optional[str] = None,
    model_id: Optional[str] = None,
) -> Dict[str, Any]:
    q = db.query(ModelRequest).filter(ModelRequest.organization_id == organization_id)
    if project_id:
        q = q.filter(ModelRequest.project_id == project_id)
    if model_id:
        q = q.filter(ModelRequest.model_id == model_id)
    rows = q.all()

    total = len(rows)
    successful = sum(1 for r in rows if r.status == "success")
    failed = total - successful
    error_rate = round((failed / total) * 100.0, 2) if total else 0.0

    latencies = sorted([r.latency_ms for r in rows])
    avg_latency = round(sum(latencies) / total, 2) if total else 0.0
    p50 = percentile(latencies, 50)
    p95 = percentile(latencies, 95)
    p99 = percentile(latencies, 99)

    input_tokens = sum(r.input_tokens for r in rows)
    output_tokens = sum(r.output_tokens for r in rows)
    total_tokens = input_tokens + output_tokens
    estimated_cost = round(sum(r.estimated_cost for r in rows), 6)

    eval_q = db.query(EvaluationRun).filter(EvaluationRun.organization_id == organization_id)
    if project_id:
        eval_q = eval_q.filter(EvaluationRun.project_id == project_id)
    if model_id:
        eval_q = eval_q.filter(EvaluationRun.model_id == model_id)
    latest_eval = eval_q.order_by(EvaluationRun.created_at.desc()).first()
    latest_eval_score = latest_eval.score if latest_eval else None

    reliability = compute_reliability_score(
        error_rate_pct=error_rate,
        p95_latency_ms=p95,
        eval_score=latest_eval_score,
    )

    inc_q = db.query(Incident).filter(
        Incident.organization_id == organization_id, Incident.status != "resolved"
    )
    if project_id:
        inc_q = inc_q.filter(Incident.project_id == project_id)
    active_incidents = inc_q.count()

    has_synthetic = any(r.is_synthetic for r in rows)

    return {
        "total_requests": total,
        "successful_requests": successful,
        "failed_requests": failed,
        "error_rate": error_rate,
        "avg_latency_ms": avg_latency,
        "p50_latency_ms": p50,
        "p95_latency_ms": p95,
        "p99_latency_ms": p99,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_total_cost": estimated_cost,
        "latest_eval_score": latest_eval_score,
        "reliability": reliability,
        "active_incidents": active_incidents,
        "data_source": "synthetic_demo" if has_synthetic else ("live" if total > 0 else "empty"),
    }
