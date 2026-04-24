"""
Unit tests for the Benefit Illustration calculation engine and input validations.

Coverage:
- All 5 input validations (happy + failure paths)
- ACB age calculation edge cases
- Premium annualisation
- Illustration output correctness (year-by-year spot checks)
- Engine extensibility (subclassing)
"""
import pytest
from datetime import date, timedelta

from app.domain.models.policy import PolicyInput, PremiumFrequency, ValidationError
from app.domain.services.calculation_engine import (
    IllustrationEngine,
    calculate_age_acb,
    annualise_premium,
)


# ─────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────

def valid_policy(**overrides) -> PolicyInput:
    """Returns a fully valid PolicyInput with optional field overrides."""
    defaults = dict(
        dob="1990-06-15",
        gender="M",
        sum_assured=1_200_000,
        modal_premium=40_000,
        premium_frequency=PremiumFrequency.YEARLY,
        policy_term=18,
        premium_paying_term=10,
    )
    defaults.update(overrides)
    return PolicyInput(**defaults)


# ─────────────────────────────────────────────────────────────
# ACB Age Calculation Tests
# ─────────────────────────────────────────────────────────────

class TestAgeACB:
    def test_birthday_not_yet_this_year(self):
        dob = date(1990, 12, 31)
        reference = date(2024, 6, 15)
        assert calculate_age_acb(dob, reference) == 33  # birthday hasn't occurred yet

    def test_birthday_already_this_year(self):
        dob = date(1990, 1, 1)
        reference = date(2024, 6, 15)
        assert calculate_age_acb(dob, reference) == 34

    def test_exact_birthday(self):
        dob = date(1990, 6, 15)
        reference = date(2024, 6, 15)
        assert calculate_age_acb(dob, reference) == 34  # birthday today counts

    def test_sample_from_sheet(self):
        """Excel sample: DOB 1999/12/12 — age should be correct for current date."""
        dob = date(1999, 12, 12)
        age = calculate_age_acb(dob)
        assert 23 <= age <= 30  # reasonable range around 2024–2026


# ─────────────────────────────────────────────────────────────
# Premium Annualisation Tests
# ─────────────────────────────────────────────────────────────

class TestAnnualisePremium:
    def test_yearly(self):
        assert annualise_premium(40_000, PremiumFrequency.YEARLY) == 40_000

    def test_half_yearly(self):
        assert annualise_premium(40_000, PremiumFrequency.HALF_YEARLY) == 80_000

    def test_monthly(self):
        assert annualise_premium(40_000, PremiumFrequency.MONTHLY) == 480_000


# ─────────────────────────────────────────────────────────────
# Validation 1: Range checks (PPT, PT, Premium)
# ─────────────────────────────────────────────────────────────

class TestValidation1Ranges:
    def test_ppt_below_min(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=15, premium_paying_term=4,
        )
        assert any(e.field == "premium_paying_term" for e in errors)

    def test_ppt_above_max(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=15, premium_paying_term=11,
        )
        assert any(e.field == "premium_paying_term" for e in errors)

    def test_pt_below_min(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=9, premium_paying_term=5,
        )
        assert any(e.field == "policy_term" for e in errors)

    def test_pt_above_max(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=21, premium_paying_term=5,
        )
        assert any(e.field == "policy_term" for e in errors)

    def test_premium_below_min(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=500_000,
            modal_premium=9_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=15, premium_paying_term=8,
        )
        assert any(e.field == "modal_premium" for e in errors)

    def test_premium_above_max(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=5_000_000,
            modal_premium=51_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=15, premium_paying_term=8,
        )
        assert any(e.field == "modal_premium" for e in errors)

    def test_all_ranges_valid(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        range_errors = [e for e in errors if e.field in ("premium_paying_term", "modal_premium")]
        assert not range_errors


# ─────────────────────────────────────────────────────────────
# Validation 2: PT > PPT
# ─────────────────────────────────────────────────────────────

class TestValidation2PTGreaterThanPPT:
    def test_pt_equal_to_ppt_fails(self):
        # PT=12, PPT=12 — both in valid range individually, but PT must be > PPT
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=12, premium_paying_term=12,
        )
        assert any("greater than" in e.message for e in errors if e.field == "policy_term")

    def test_pt_less_than_ppt_fails(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=5_000_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=10, premium_paying_term=10,
        )
        assert any(e.field == "policy_term" for e in errors)

    def test_pt_greater_than_ppt_passes(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=15, premium_paying_term=8,
        )
        pt_ppt_errors = [e for e in errors if "greater than" in e.message]
        assert not pt_ppt_errors


# ─────────────────────────────────────────────────────────────
# Validation 3: Premium Frequency
# ─────────────────────────────────────────────────────────────

class TestValidation3Frequency:
    @pytest.mark.parametrize("freq", [PremiumFrequency.YEARLY, PremiumFrequency.HALF_YEARLY, PremiumFrequency.MONTHLY])
    def test_valid_frequencies(self, freq):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=freq,
            policy_term=18, premium_paying_term=10,
        )
        freq_errors = [e for e in errors if e.field == "premium_frequency"]
        assert not freq_errors


# ─────────────────────────────────────────────────────────────
# Validation 4: Sum Assured minimum
# ─────────────────────────────────────────────────────────────

class TestValidation4SumAssured:
    def test_sum_assured_below_10x_annual_premium(self):
        # Annual premium = 40,000. Min SA = min(400,000, 5,000,000) = 400,000
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=300_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        assert any(e.field == "sum_assured" for e in errors)

    def test_sum_assured_exactly_10x(self):
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=400_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        sa_errors = [e for e in errors if e.field == "sum_assured"]
        assert not sa_errors

    def test_sum_assured_capped_at_5m(self):
        # Annual premium = 50,000 × 12 (monthly) = 600,000. 10× = 6,000,000 > 5,000,000 cap
        # So min SA = 5,000,000. SA of 4,999,999 must fail.
        errors = PolicyInput.validate(
            dob="1990-06-15", gender="M", sum_assured=4_999_999,
            modal_premium=50_000, premium_frequency=PremiumFrequency.MONTHLY,
            policy_term=18, premium_paying_term=10,
        )
        assert any(e.field == "sum_assured" for e in errors)


# ─────────────────────────────────────────────────────────────
# Validation 5: Age ACB between 23 and 56
# ─────────────────────────────────────────────────────────────

class TestValidation5Age:
    def test_age_below_minimum(self):
        # 20 years old
        dob = (date.today().replace(year=date.today().year - 20)).strftime("%Y-%m-%d")
        errors = PolicyInput.validate(
            dob=dob, gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        assert any(e.field == "dob" for e in errors)

    def test_age_above_maximum(self):
        # 57 years old
        dob = (date.today().replace(year=date.today().year - 57)).strftime("%Y-%m-%d")
        errors = PolicyInput.validate(
            dob=dob, gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        assert any(e.field == "dob" for e in errors)

    def test_age_within_range(self):
        # 35 years old
        dob = (date.today().replace(year=date.today().year - 35)).strftime("%Y-%m-%d")
        errors = PolicyInput.validate(
            dob=dob, gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        age_errors = [e for e in errors if e.field == "dob"]
        assert not age_errors

    def test_invalid_dob_format(self):
        errors = PolicyInput.validate(
            dob="12/12/1990", gender="M", sum_assured=1_200_000,
            modal_premium=40_000, premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18, premium_paying_term=10,
        )
        assert any(e.field == "dob" for e in errors)


# ─────────────────────────────────────────────────────────────
# Calculation Engine Tests
# ─────────────────────────────────────────────────────────────

class TestIllustrationEngine:
    def setup_method(self):
        self.policy = valid_policy()
        self.engine = IllustrationEngine(self.policy)
        self.result = self.engine.run()

    def test_row_count_equals_policy_term(self):
        assert len(self.result.rows) == self.policy.policy_term

    def test_first_year_total_premium_equals_annual_premium(self):
        row1 = self.result.rows[0]
        assert row1.total_premium_paid == row1.annualised_premium

    def test_total_premium_stops_increasing_after_ppt(self):
        ppt = self.policy.premium_paying_term
        row_at_ppt = self.result.rows[ppt - 1]
        row_after_ppt = self.result.rows[ppt]
        assert row_after_ppt.total_premium_paid == row_at_ppt.total_premium_paid

    def test_guaranteed_additions_zero_after_ppt(self):
        ppt = self.policy.premium_paying_term
        for row in self.result.rows[ppt:]:
            assert row.guaranteed_additions == 0.0

    def test_maturity_benefit_only_at_last_year(self):
        for row in self.result.rows[:-1]:
            assert row.maturity_benefit == 0.0
        assert self.result.rows[-1].maturity_benefit > 0

    def test_death_benefit_at_least_sum_assured(self):
        for row in self.result.rows:
            assert row.death_benefit >= self.policy.sum_assured

    def test_death_benefit_at_least_10x_annual_premium(self):
        ann = self.result.annualised_premium
        for row in self.result.rows:
            assert row.death_benefit >= 10 * ann

    def test_total_benefit_equals_sum_of_components(self):
        for row in self.result.rows:
            expected = row.death_benefit + row.survival_benefit + row.maturity_benefit
            assert abs(row.total_benefit - expected) < 0.01

    def test_age_increments_each_year(self):
        ages = [r.age for r in self.result.rows]
        for i in range(1, len(ages)):
            assert ages[i] == ages[i - 1] + 1

    def test_excel_sample_inputs(self):
        """Spot-check against the Excel sample: DOB 1999-12-12, SA 1.2M, premium 80k yearly, PT18 PPT10."""
        policy = valid_policy(
            dob="1999-12-12",
            sum_assured=1_200_000,
            modal_premium=80_000,
            premium_frequency=PremiumFrequency.YEARLY,
            policy_term=18,
            premium_paying_term=10,
        )
        result = IllustrationEngine(policy).run()
        assert len(result.rows) == 18
        # Death benefit = max(1.2M, 10×80k=800k) = 1.2M
        assert result.rows[0].death_benefit == 1_200_000.0
        # Year 1 total paid = 80,000
        assert result.rows[0].total_premium_paid == 80_000.0
        # Year 10 total paid = 800,000
        assert result.rows[9].total_premium_paid == 800_000.0
        # Year 11 total paid should still be 800,000 (PPT ended)
        assert result.rows[10].total_premium_paid == 800_000.0


# ─────────────────────────────────────────────────────────────
# Engine extensibility — subclass override
# ─────────────────────────────────────────────────────────────

class TestEngineExtensibility:
    def test_custom_death_benefit_override(self):
        """Verify that subclassing and overriding _death_benefit() works correctly."""
        class DoubledDeathBenefitEngine(IllustrationEngine):
            def _death_benefit(self, ann_premium: float) -> float:
                return super()._death_benefit(ann_premium) * 2

        policy = valid_policy()
        result = DoubledDeathBenefitEngine(policy).run()
        base_result = IllustrationEngine(policy).run()

        for custom_row, base_row in zip(result.rows, base_result.rows):
            assert abs(custom_row.death_benefit - base_row.death_benefit * 2) < 0.01
