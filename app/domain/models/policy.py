"""
Policy domain models.
Contains the PolicyInput dataclass + all 5 input validations as per the Excel sheet.
Validation logic is pure Python — no DB or HTTP dependencies.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import date, datetime
from typing import List


class PremiumFrequency(str, enum.Enum):
    YEARLY = "YEARLY"
    HALF_YEARLY = "HALF-YEARLY"
    MONTHLY = "MONTHLY"


@dataclass
class ValidationError:
    field: str
    message: str


@dataclass
class PolicyInput:
    """Validated policy input. Construct via PolicyInput.create() to run all validations."""
    dob: str                          # YYYY-MM-DD
    gender: str                       # M or F
    sum_assured: float
    modal_premium: float
    premium_frequency: PremiumFrequency
    policy_term: int                  # PT
    premium_paying_term: int          # PPT

    # Class-level constant (also set by engine for extensibility)
    GA_RATE: float = 0.05

    @classmethod
    def create(cls, **kwargs) -> "PolicyInput":
        """
        Factory method — runs all 5 validations before constructing.
        Raises ValueError with a descriptive message if any validation fails.
        """
        errors = cls.validate(**kwargs)
        if errors:
            messages = "; ".join(f"{e.field}: {e.message}" for e in errors)
            raise ValueError(f"Validation failed — {messages}")
        return cls(**kwargs)

    @staticmethod
    def validate(dob: str,gender: str,sum_assured: float,modal_premium: float,premium_frequency,policy_term: int,premium_paying_term: int,
) -> List[ValidationError]:
        """
        Runs all 5 validations from the Excel Inputs sheet.
        Returns a list of ValidationError (empty list = all valid).
        """
        errors: List[ValidationError] = []

        # ── Validation 1: Range checks for PPT, PT, and Premium ──────────────
        if not (5 <= premium_paying_term <= 10):
            errors.append(ValidationError(
                field="premium_paying_term",
                message=f"PPT must be between 5 and 10. Got {premium_paying_term}."
            ))
        if not (10 <= policy_term <= 20):
            errors.append(ValidationError(
                field="policy_term",
                message=f"PT must be between 10 and 20. Got {policy_term}."
            ))
        if not (10_000 <= modal_premium <= 50_000):
            errors.append(ValidationError(
                field="modal_premium",
                message=f"Premium must be between ₹10,000 and ₹50,000. Got {modal_premium}."
            ))

        # ── Validation 2: PT must be greater than PPT ─────────────────────────
        if policy_term <= premium_paying_term:
            errors.append(ValidationError(
                field="policy_term",
                message=f"Policy Term ({policy_term}) must be greater than Premium Paying Term ({premium_paying_term})."
            ))

        # ── Validation 3: Premium frequency must be one of the allowed values ─
        allowed_frequencies = [f.value for f in PremiumFrequency]
        freq_value = premium_frequency.value if isinstance(premium_frequency, PremiumFrequency) else premium_frequency
        if freq_value not in allowed_frequencies:
            errors.append(ValidationError(
                field="premium_frequency",
                message=f"Frequency must be one of {allowed_frequencies}. Got '{freq_value}'."
            ))

        # ── Validation 4: Sum Assured must be at least min(10× annual premium, 5,000,000) ─
        FREQ_MULTIPLIERS = {"Yearly": 1, "Half-Yearly": 2, "Monthly": 12}
        multiplier = FREQ_MULTIPLIERS.get(freq_value, 1)
        annualised = modal_premium * multiplier
        min_sum_assured = min(10 * annualised, 5_000_000)
        if sum_assured < min_sum_assured:
            errors.append(ValidationError(
                field="sum_assured",
                message=(
                    f"Sum Assured must be at least ₹{min_sum_assured:,.0f} "
                    f"(min of 10× annualised premium or ₹50,00,000). Got ₹{sum_assured:,.0f}."
                )
            ))

        # ── Validation 5: Age (ACB) must be between 23 and 56 ────────────────
        try:
            dob_date = datetime.strptime(dob, "%Y-%m-%d").date()
            today = date.today()
            age = today.year - dob_date.year
            if (today.month, today.day) < (dob_date.month, dob_date.day):
                age -= 1
            if not (23 <= age <= 56):
                errors.append(ValidationError(
                    field="dob",
                    message=f"Age (ACB) must be between 23 and 56. Computed age: {age}."
                ))
        except ValueError:
            errors.append(ValidationError(
                field="dob",
                message="DOB must be in YYYY-MM-DD format."
            ))

        return errors
