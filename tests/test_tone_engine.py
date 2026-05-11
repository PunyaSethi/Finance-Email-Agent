"""Tests for the tone escalation engine."""

from agent.tone_engine import classify_stage, is_escalated


def test_classify_stage_standard_ranges() -> None:
    """Classify representative overdue day counts into stages.

    Args:
        None.

    Returns:
        None.
    """
    assert classify_stage(3) == 1
    assert classify_stage(10) == 2
    assert classify_stage(17) == 3
    assert classify_stage(25) == 4
    assert classify_stage(35) == 5


def test_is_escalated() -> None:
    """Identify only Stage 5 as escalated.

    Args:
        None.

    Returns:
        None.
    """
    assert is_escalated(5) is True
    assert is_escalated(3) is False


def test_classify_stage_edge_cases() -> None:
    """Classify boundary values correctly.

    Args:
        None.

    Returns:
        None.
    """
    assert classify_stage(0) == 1
    assert classify_stage(7) == 1
    assert classify_stage(8) == 2
    assert classify_stage(30) == 4
    assert classify_stage(31) == 5
