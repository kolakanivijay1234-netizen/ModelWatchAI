from typing import Any, Dict, List, Tuple
from sqlalchemy.orm import Session
from app.models.models import (
    EvaluationCase,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
    ModelBaseline,
    ModelEndpoint,
)


def evaluate_single_case(case: EvaluationCase, actual_output: str) -> Tuple[bool, float, Dict[str, Any]]:
    details: Dict[str, Any] = {"check_mode": case.check_mode}
    text = (actual_output or "").strip()
    text_lower = text.lower()

    length_ok = case.min_length <= len(text) <= case.max_length
    details["length_ok"] = length_ok
    details["actual_length"] = len(text)

    if case.check_mode == "exact" and case.expected_answer:
        exact_ok = text_lower == case.expected_answer.strip().lower()
        details["exact_match"] = exact_ok
        passed = exact_ok and length_ok
        score = 100.0 if passed else (30.0 if length_ok else 0.0)
        return passed, score, details

    keywords: List[str] = case.required_keywords or []
    if keywords:
        matched = [kw for kw in keywords if kw.lower() in text_lower]
        missing = [kw for kw in keywords if kw.lower() not in text_lower]
        ratio = len(matched) / len(keywords)
        details["matched_keywords"] = matched
        details["missing_keywords"] = missing
        score = round(ratio * 100.0, 1)
        passed = (ratio >= 0.7) and length_ok
        return passed, score, details

    passed = length_ok
    score = 100.0 if passed else 20.0
    return passed, score, details


def generate_synthetic_response(case: EvaluationCase, quality_mode: str = "normal") -> str:
    if quality_mode == "degraded":
        return "I am not completely sure about that request right now. Please try again later."
    if case.expected_answer:
        return case.expected_answer
    kws = case.required_keywords or []
    if kws:
        return "Here is the helpful support response covering: " + ", ".join(kws) + "."
    return "Your request has been handled according to our support policy."


def run_evaluation(
    db: Session,
    organization_id: str,
    model: ModelEndpoint,
    dataset: EvaluationDataset,
    quality_mode: str = "normal",
    custom_outputs: Dict[str, str] | None = None,
) -> EvaluationRun:
    cases = db.query(EvaluationCase).filter(EvaluationCase.dataset_id == dataset.id).all()
    if not cases:
        raise ValueError("Evaluation dataset has no benchmark cases.")

    prev_run = (
        db.query(EvaluationRun)
        .filter(
            EvaluationRun.organization_id == organization_id,
            EvaluationRun.model_id == model.id,
            EvaluationRun.dataset_id == dataset.id,
        )
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )

    run = EvaluationRun(
        organization_id=organization_id,
        project_id=model.project_id,
        model_id=model.id,
        dataset_id=dataset.id,
        score=0.0,
        pass_rate=0.0,
        total_cases=len(cases),
        passed_cases=0,
        failed_cases=0,
        baseline_score=prev_run.score if prev_run else None,
        reported_model_version=model.reported_version,
        is_synthetic=dataset.is_synthetic or model.is_synthetic,
    )
    db.add(run)
    db.flush()

    passed_count = 0
    total_score = 0.0
    for idx, case in enumerate(cases):
        if custom_outputs and case.id in custom_outputs:
            output = custom_outputs[case.id]
        else:
            output = generate_synthetic_response(case, quality_mode=quality_mode)
        passed, case_score, details = evaluate_single_case(case, output)
        if passed:
            passed_count += 1
        total_score += case_score
        db.add(
            EvaluationResult(
                run_id=run.id,
                case_id=case.id,
                actual_output=output,
                passed=passed,
                score=case_score,
                check_details=details,
                human_review_status="pending",
                latency_ms=180.0 + idx * 12.0,
            )
        )

    avg_score = round(total_score / len(cases), 2)
    pass_rate = round((passed_count / len(cases)) * 100.0, 2)
    run.score = avg_score
    run.pass_rate = pass_rate
    run.passed_cases = passed_count
    run.failed_cases = len(cases) - passed_count
    if run.baseline_score is not None:
        run.score_delta = round(avg_score - run.baseline_score, 2)

    # Update baseline tracking for drift detection
    baseline = (
        db.query(ModelBaseline)
        .filter(
            ModelBaseline.organization_id == organization_id,
            ModelBaseline.model_id == model.id,
            ModelBaseline.metric_name == "eval_score",
        )
        .first()
    )
    if not baseline:
        db.add(
            ModelBaseline(
                organization_id=organization_id,
                model_id=model.id,
                metric_name="eval_score",
                baseline_value=str(avg_score),
                current_value=str(avg_score),
                difference="0.0",
                drift_detected=False,
                severity="info",
                evidence={"run_id": run.id, "dataset_id": dataset.id},
            )
        )
    else:
        base_val = float(baseline.baseline_value)
        diff = round(avg_score - base_val, 2)
        baseline.current_value = str(avg_score)
        baseline.difference = str(diff)
        baseline.drift_detected = diff <= -15.0
        baseline.severity = "high" if diff <= -25.0 else ("medium" if diff <= -15.0 else "info")
        baseline.evidence = {"run_id": run.id, "baseline_score": base_val, "current_score": avg_score}

    db.commit()
    db.refresh(run)
    return run
