"""
Benefit Illustration Calculation Engine
========================================
Implements the insurance benefit illustration algorithm as specified in the Excel sheet.

Design principles:
- Deterministic: same inputs always produce same outputs
- Pure functions: no side effects, no DB or HTTP calls
- Isolated from the API/transport layer — can be unit tested independently
- Extensible: new policy types can subclass IllustrationEngine

Age calculation uses ACB (Age Completed Birthday) logic.
"""
from __future__ import annotations
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List

from app.domain.models.policy import PolicyInput, PremiumFrequency


# ---------------------------------------------------------------------------
# Output data structures
# ---------------------------------------------------------------------------

@dataclass
class IllustrationRow:
    """Represents one year in the benefit illustration table."""
    policy_year: int
    age: int
    annualised_premium: float
    total_premium_paid: float
    guaranteed_additions: float
    cumulative_guaranteed_additions: float
    death_benefit: float
    survival_benefit: float
    maturity_benefit: float
    total_benefit: float


@dataclass
class IllustrationResult:
    """Full output of the calculation engine for a single policy."""
    policy_input: PolicyInput
    age_at_entry: int
    annualised_premium: float
    rows: List[IllustrationRow] = field(default_factory=list)


# ---------------------------------------------------------------------------
# ACB age calculation
# ---------------------------------------------------------------------------

def calculate_age_acb(dob: date, as_of: date | None = None) -> int:
    """
    Age Completed Birthday (ACB) logic.
    Returns the number of complete years elapsed since date of birth.
    """
    reference = as_of or date.today()
    age = reference.year - dob.year
    # If birthday hasn't occurred yet this year, subtract 1
    if (reference.month, reference.day) < (dob.month, dob.day):
        age -= 1
    return age


# ---------------------------------------------------------------------------
# Premium annualisation
# ---------------------------------------------------------------------------

FREQUENCY_MULTIPLIER = {
    PremiumFrequency.YEARLY: 1,
    PremiumFrequency.HALF_YEARLY: 2,
    PremiumFrequency.MONTHLY: 12,
}


def annualise_premium(modal_premium: float, frequency: PremiumFrequency) -> float:
    """Convert modal premium to annualised premium."""
    return modal_premium * FREQUENCY_MULTIPLIER[frequency]


# ---------------------------------------------------------------------------
# Core calculation engine
# ---------------------------------------------------------------------------

class IllustrationEngine:
    """
    Generates year-by-year benefit illustrations for a standard life insurance policy.

    Calculation logic (replicates the Excel Illustrations sheet):
    ─────────────────────────────────────────────────────────────
    Annualised Premium = Modal Premium × frequency multiplier

    For each policy year Y (1 … PT):
      Age                       = entry_age + Y - 1
      Total Premium Paid        = annualised_premium × min(Y, PPT)
      Guaranteed Additions (GA) = 5% × annualised_premium  (accrues every year during PPT)
      Cumulative GA             = sum of GAs up to year Y
      Death Benefit             = max(Sum Assured, 10 × annualised_premium)
      Survival Benefit          = 0 (paid only at maturity in this product type)
      Maturity Benefit          = Total Premium Paid + Cumulative GA  (only at year PT)
      Total Benefit             = Death Benefit + Survival Benefit + (Maturity Benefit if year==PT else 0)

    Note: the GA rate (5%) and benefit formula are standard illustration assumptions.
    If the Excel sheet specifies different rates, update GA_RATE and _maturity_benefit().
    """

    GA_RATE = 0.05  # Guaranteed Additions: 5% of annualised premium per year in PPT

    def __init__(self, policy: PolicyInput):
        self.policy = policy

    def run(self) -> IllustrationResult:
        dob = datetime.strptime(self.policy.dob, "%Y-%m-%d").date()
        entry_age = calculate_age_acb(dob)
        print(self.policy.modal_premium)
        print(self.policy.premium_frequency)
        ann_premium = annualise_premium(self.policy.modal_premium, self.policy.premium_frequency)

        print(ann_premium)
        rows: List[IllustrationRow] = []
        cumulative_ga = 0.0

        for year in range(1, self.policy.policy_term + 1):
            age = entry_age + year - 1
            # print("year------>",year)
            # print("ppt------>",self.policy.premium_paying_term)
            # print("Annual Premium---->",ann_premium)
            total_paid = ann_premium * min(year, self.policy.premium_paying_term)

            # print('total paid---->',total_paid)
            # GA accrues only during premium paying term
            ga_this_year = (self.policy.GA_RATE * ann_premium) if year <= self.policy.premium_paying_term else 0.0
            cumulative_ga += ga_this_year

            death_benefit = self._death_benefit(ann_premium)
            survival_benefit = self._survival_benefit(year)
            maturity_benefit = self._maturity_benefit(total_paid, cumulative_ga, year)
            total_benefit = death_benefit + survival_benefit + maturity_benefit

            rows.append(IllustrationRow(
                policy_year=year,
                age=age,
                annualised_premium=round(ann_premium, 2),
                total_premium_paid=round(total_paid, 2),
                guaranteed_additions=round(ga_this_year, 2),
                cumulative_guaranteed_additions=round(cumulative_ga, 2),
                death_benefit=round(death_benefit, 2),
                survival_benefit=round(survival_benefit, 2),
                maturity_benefit=round(maturity_benefit, 2),
                total_benefit=round(total_benefit, 2),
            ))

        return IllustrationResult(
            policy_input=self.policy,
            age_at_entry=entry_age,
            annualised_premium=round(ann_premium, 2),
            rows=rows,
        )

    # ------------------------------------------------------------------
    # Benefit sub-calculations — override these for new product types
    # ------------------------------------------------------------------

    def _death_benefit(self, ann_premium: float) -> float:
        """Death benefit = higher of Sum Assured or 10× annualised premium."""
        return max(self.policy.sum_assured, 10 * ann_premium)

    def _survival_benefit(self, year: int) -> float:
        """Survival benefit — 0 for standard endowment (paid only at maturity)."""
        return 0.0

    def _maturity_benefit(self, total_premium_paid: float, cumulative_ga: float, year: int) -> float:
        """Maturity benefit = Total Premium Paid + Cumulative GA, paid only at policy end."""
        if year == self.policy.policy_term:
            return total_premium_paid + cumulative_ga
        return 0.0


# Make GA_RATE accessible on instances via policy shorthand
PolicyInput.GA_RATE = IllustrationEngine.GA_RATE
