from typing import Tuple
from sqlalchemy.orm import Session
from app.models.models import ProviderPricing

DEFAULT_ESTIMATE_INPUT_PER_1K = 0.0015
DEFAULT_ESTIMATE_OUTPUT_PER_1K = 0.0020


def ensure_default_pricing(db: Session) -> None:
    defaults = [
        ("synthetic", "support-llm-v1", 0.0010, 0.0020, "Configurable synthetic demo pricing"),
        ("synthetic", "support-llm-v2", 0.0015, 0.0030, "Configurable synthetic demo pricing"),
        ("openai", "gpt-4o-mini", 0.00015, 0.0006, "Configurable estimate — verify with provider"),
        ("anthropic", "claude-3-5-sonnet", 0.0030, 0.0150, "Configurable estimate — verify with provider"),
        ("google", "gemini-1.5-flash", 0.000075, 0.0003, "Configurable estimate — verify with provider"),
    ]
    for provider, model_id, inp, out, notes in defaults:
        exists = (
            db.query(ProviderPricing)
            .filter(ProviderPricing.provider == provider, ProviderPricing.model_identifier == model_id)
            .first()
        )
        if not exists:
            db.add(
                ProviderPricing(
                    provider=provider,
                    model_identifier=model_id,
                    input_cost_per_1k=inp,
                    output_cost_per_1k=out,
                    is_configurable_estimate=True,
                    notes=notes,
                )
            )
    db.commit()


def estimate_cost(
    db: Session,
    provider: str,
    model_identifier: str,
    input_tokens: int,
    output_tokens: int,
) -> Tuple[float, str]:
    pricing = (
        db.query(ProviderPricing)
        .filter(
            ProviderPricing.provider == provider,
            ProviderPricing.model_identifier == model_identifier,
        )
        .first()
    )
    if not pricing:
        cost = (input_tokens / 1000.0) * DEFAULT_ESTIMATE_INPUT_PER_1K + (
            output_tokens / 1000.0
        ) * DEFAULT_ESTIMATE_OUTPUT_PER_1K
        return round(cost, 6), "unavailable"

    cost = (input_tokens / 1000.0) * pricing.input_cost_per_1k + (
        output_tokens / 1000.0
    ) * pricing.output_cost_per_1k
    return round(cost, 6), "estimated"
