"""
Policy calculation routes.
Orchestrates: validation → engine → persistence → response.
Business logic lives in the domain layer, not here.
"""
import logging
import uuid
import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.domain.models.policy import PolicyInput, PremiumFrequency, ValidationError
from app.domain.services.calculation_engine import IllustrationEngine
from app.infrastructure.database.session import get_db
from app.infrastructure.database.models import User, Calculation
from app.infrastructure.repositories.repositories import PolicyRepository, CalculationRepository
from app.schemas.schemas import (PolicyCalculationRequest,IllustrationResponse,IllustrationRowResponse,ValidationErrorDetail,ValidationErrorResponse,
)

router = APIRouter(prefix="/policy", tags=["Policy"])
logger = logging.getLogger(__name__)


@router.post("/calculate", response_model=IllustrationResponse, status_code=status.HTTP_200_OK)
def calculate_policy(
    payload: PolicyCalculationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Run benefit illustration calculation for a single policy.
    Validates all 5 inputs, runs the engine, persists results, and returns tabular data.
    """
    # ── Step 1: Domain-level validation (all 5 rules) ──────────────────────
    try:
        freq = PremiumFrequency(payload.premium_frequency)
        print("freq---------->",freq)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid premium_frequency. Must be one of: {[f.value for f in PremiumFrequency]}"
        )

    validation_errors: list[ValidationError] = PolicyInput.validate(
        dob=payload.dob,
        gender=payload.gender,
        sum_assured=payload.sum_assured,
        modal_premium=payload.modal_premium,
        premium_frequency=freq,
        policy_term=payload.policy_term,
        premium_paying_term=payload.premium_paying_term,
    )

    if validation_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Input validation failed",
                "errors": [{"field": e.field, "message": e.message} for e in validation_errors]
            }
        )

    # ── Step 2: Construct domain object (safe — already validated) ──────────
    policy_input = PolicyInput(
        dob=payload.dob,
        gender=payload.gender,
        sum_assured=payload.sum_assured,
        modal_premium=payload.modal_premium,
        premium_frequency=freq,
        policy_term=payload.policy_term,
        premium_paying_term=payload.premium_paying_term,
    )

    # ── Step 3: Run calculation engine ────────────────────────────────────
    engine = IllustrationEngine(policy_input)
    result = engine.run()
    print(result)

    # ── Step 4: Persist policy and calculation rows ────────────────────────
    policy_repo = PolicyRepository(db)
    calc_repo = CalculationRepository(db)

    db_policy = policy_repo.create(
        user_id=current_user.id,
        dob=payload.dob,
        gender=payload.gender,
        sum_assured=payload.sum_assured,
        modal_premium=payload.modal_premium,
        premium_frequency=freq,
        policy_term=payload.policy_term,
        premium_paying_term=payload.premium_paying_term,
    )

    calc_rows = [
        Calculation(
            policy_id=db_policy.id,
            policy_year=row.policy_year,
            age=row.age,
            annualised_premium=row.annualised_premium,
            total_premium_paid=row.total_premium_paid,
            death_benefit=row.death_benefit,
            survival_benefit=row.survival_benefit,
            maturity_benefit=row.maturity_benefit,
            guaranteed_additions=row.guaranteed_additions,
            total_benefit=row.total_benefit,
        )
        for row in result.rows
    ]
    calc_repo.bulk_create(calc_rows)

    logger.info("Calculation complete: policy_id=%s years=%d", db_policy.id, len(result.rows))

    # ── Step 5: Build response ────────────────────────────────────────────
    return IllustrationResponse(
        policy_id=str(db_policy.id),
        age_at_entry=result.age_at_entry,
        annualised_premium=result.annualised_premium,
        rows=[IllustrationRowResponse(**vars(row)) for row in result.rows],
    )


@router.get("/illustration/{policy_id}", response_model=IllustrationResponse)
def get_illustration(
    policy_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve a previously computed illustration by policy ID."""
    try:
        pid = uuid.UUID(policy_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid policy_id format")

    policy_repo = PolicyRepository(db)
    db_policy = policy_repo.get_by_id(pid)

    if not db_policy or str(db_policy.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Policy not found")

    calc_repo = CalculationRepository(db)
    calc_rows = calc_repo.get_by_policy(pid)

    if not calc_rows:
        raise HTTPException(status_code=404, detail="No illustration data found for this policy")

    from app.domain.services.calculation_engine import calculate_age_acb, annualise_premium
    from datetime import datetime
    dob = datetime.strptime(db_policy.dob, "%Y-%m-%d").date()
    freq = PremiumFrequency(db_policy.premium_frequency.value)

    return IllustrationResponse(
        policy_id=policy_id,
        age_at_entry=calculate_age_acb(dob),
        annualised_premium=annualise_premium(db_policy.modal_premium, freq),
        rows=[
            IllustrationRowResponse(
                policy_year=r.policy_year,
                age=r.age,
                annualised_premium=r.annualised_premium,
                total_premium_paid=r.total_premium_paid,
                guaranteed_additions=r.guaranteed_additions,
                cumulative_guaranteed_additions=r.guaranteed_additions,  # stored cumulative
                death_benefit=r.death_benefit,
                survival_benefit=r.survival_benefit,
                maturity_benefit=r.maturity_benefit,
                total_benefit=r.total_benefit,
            )
            for r in calc_rows
        ],
    )
