"""AL4-18 (1.0.2): a closed-form global significance printed beside a toys' check whose 95% interval excludes it says
so, with how far; one inside the interval says nothing more."""
from __future__ import annotations

from adroit.inference import look_elsewhere
from adroit.orchestrator.signal import closed_form_remark


def test_the_library_signal_case_says_its_closed_form_lies_below_the_toys_interval() -> None:
    k, toys = 78, 200_000                   # p_toys = 3.9 × 10⁻⁴, 95% interval 3.08–4.87 × 10⁻⁴: the audit's case
    low, high = look_elsewhere.p_interval(k, toys)
    assert low > 3.0e-4                      # the interval excludes the closed form, p = 3.00 × 10⁻⁴
    remark = closed_form_remark(3.0e-4, k, toys)
    assert remark.startswith("; the closed form lies below the toys' 95% interval") and "σ at its edge" in remark


def test_a_closed_form_inside_the_interval_adds_nothing() -> None:
    assert closed_form_remark(3.9e-4, 78, 200_000) == ""
