"""Tone escalation logic for overdue invoice follow-up."""

from __future__ import annotations

from agent.config import ESCALATION_THRESHOLDS, STAGE_LABELS


def classify_stage(days_overdue: int) -> int:
    """Return the escalation stage for an overdue invoice.

    Args:
        days_overdue: Number of days past the invoice due date.

    Returns:
        Stage number from 1 to 5. Values <= 0 are treated as Stage 1 for edge safety.
    """
    if days_overdue <= 0:
        return 1
    for stage, (start_day, end_day) in ESCALATION_THRESHOLDS.items():
        if start_day <= days_overdue <= end_day:
            return stage
    return 5


def get_tone_label(stage: int) -> str:
    """Return a human-readable label for an escalation stage.

    Args:
        stage: Escalation stage number.

    Returns:
        Tone label for the supplied stage.

    Raises:
        ValueError: If the stage is outside the supported range.
    """
    if stage not in STAGE_LABELS:
        raise ValueError(f"Unsupported stage: {stage}")
    return STAGE_LABELS[stage]


def is_escalated(stage: int) -> bool:
    """Return whether an invoice should be flagged for legal review.

    Args:
        stage: Escalation stage number.

    Returns:
        True when the stage is 5, otherwise False.
    """
    return stage == 5


def get_stage_instructions(stage: int) -> dict[str, str | int]:
    """Return tone, key message, CTA, and urgency for a stage.

    Args:
        stage: Escalation stage number.

    Returns:
        Dictionary with tone, key_message, cta, and urgency_level keys.

    Raises:
        ValueError: If the stage is outside the supported range.
    """
    instructions: dict[int, dict[str, str | int]] = {
        1: {
            "tone": "Warm & Friendly",
            "key_message": "gentle reminder, assume oversight",
            "cta": "payment link",
            "urgency_level": 1,
        },
        2: {
            "tone": "Polite but Firm",
            "key_message": "payment pending, request confirmation",
            "cta": "confirm payment date",
            "urgency_level": 2,
        },
        3: {
            "tone": "Formal & Serious",
            "key_message": "escalating concern, mention credit impact",
            "cta": "respond within 48 hrs",
            "urgency_level": 3,
        },
        4: {
            "tone": "Stern & Urgent",
            "key_message": "final reminder, mention legal escalation",
            "cta": "pay immediately",
            "urgency_level": 4,
        },
        5: {
            "tone": "No email generated",
            "key_message": "flag for legal/finance manager review",
            "cta": "human review required",
            "urgency_level": 5,
        },
    }
    if stage not in instructions:
        raise ValueError(f"Unsupported stage: {stage}")
    return instructions[stage]
