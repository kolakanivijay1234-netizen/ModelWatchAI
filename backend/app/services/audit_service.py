import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models.models import AuditEvent

GENESIS_HASH = "0" * 64


def compute_event_hash(
    sequence_num: int,
    timestamp_iso: str,
    actor_email: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str],
    metadata: Dict[str, Any],
    previous_hash: str,
) -> str:
    payload = {
        "sequence_num": sequence_num,
        "timestamp": timestamp_iso,
        "actor_email": actor_email,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id or "",
        "metadata": metadata or {},
        "previous_hash": previous_hash,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    organization_id: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    actor_email: str = "system",
    metadata: Optional[Dict[str, Any]] = None,
) -> AuditEvent:
    last_event = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.sequence_num.desc())
        .first()
    )
    seq = (last_event.sequence_num + 1) if last_event else 1
    prev_hash = last_event.current_hash if last_event else GENESIS_HASH
    ts = datetime.now(timezone.utc)
    ts_iso = ts.replace(microsecond=0).isoformat()
    meta = metadata or {}

    current_hash = compute_event_hash(
        sequence_num=seq,
        timestamp_iso=ts_iso,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata=meta,
        previous_hash=prev_hash,
    )

    event = AuditEvent(
        organization_id=organization_id,
        sequence_num=seq,
        timestamp=ts.replace(microsecond=0),
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata_json=meta,
        previous_hash=prev_hash,
        current_hash=current_hash,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def verify_audit_chain(db: Session, organization_id: str) -> Dict[str, Any]:
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.sequence_num.asc())
        .all()
    )
    expected_prev = GENESIS_HASH
    for event in events:
        if event.previous_hash != expected_prev:
            return {
                "valid": False,
                "checked_count": len(events),
                "broken_at_sequence": event.sequence_num,
                "broken_event_id": event.id,
                "reason": "Previous hash link mismatch — chain integrity broken.",
            }
        ts = event.timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ts_iso = ts.replace(microsecond=0).isoformat()
        recomputed = compute_event_hash(
            sequence_num=event.sequence_num,
            timestamp_iso=ts_iso,
            actor_email=event.actor_email,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            metadata=event.metadata_json or {},
            previous_hash=event.previous_hash,
        )
        if recomputed != event.current_hash:
            return {
                "valid": False,
                "checked_count": len(events),
                "broken_at_sequence": event.sequence_num,
                "broken_event_id": event.id,
                "reason": "Event hash mismatch — record content may have been modified.",
            }
        expected_prev = event.current_hash

    return {
        "valid": True,
        "checked_count": len(events),
        "broken_at_sequence": None,
        "broken_event_id": None,
        "reason": "All audit log hashes and links are valid.",
        "note": (
            "Hash chaining detects modifications to recorded history, but cannot prevent "
            "a privileged database operator from rewriting the entire chain without external anchoring."
        ),
    }
