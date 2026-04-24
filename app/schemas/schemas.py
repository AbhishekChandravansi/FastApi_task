"""
Pydantic schemas for request validation and response serialisation.
Kept separate from domain models — transport layer concerns only.
"""
from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field, field_validator
import re


# ─── Auth ────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., pattern=r"^[^@]+@[^@]+\.[^@]+$")
    password: str = Field(..., min_length=8)
    name: Optional[str] = None
    dob: Optional[str] = None      # YYYY-MM-DD — stored encrypted
    mobile: Optional[str] = None   # stored encrypted

    @field_validator("mobile")
    @classmethod
    def mobile_digits(cls, v):
        if v and not re.match(r"^\d{10}$", v):
            raise ValueError("Mobile must be 10 digits")
        return v


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ─── Policy Calculation ──────────────────────────────────────

class PolicyCalculationRequest(BaseModel):
    dob: str = Field(..., description="Date of birth in YYYY-MM-DD format")
    gender: str = Field(..., pattern="^[MF]$")
    sum_assured: float = Field(..., gt=0)
    modal_premium: float = Field(..., gt=0)
    premium_frequency: str = Field(..., description="Yearly | Half-Yearly | Monthly")
    policy_term: int = Field(..., ge=10, le=20, description="PT: 10–20 years")
    premium_paying_term: int = Field(..., ge=5, le=10, description="PPT: 5–10 years")


class IllustrationRowResponse(BaseModel):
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


class IllustrationResponse(BaseModel):
    policy_id: str
    age_at_entry: int
    annualised_premium: float
    rows: List[IllustrationRowResponse]


class ValidationErrorDetail(BaseModel):
    field: str
    message: str


class ValidationErrorResponse(BaseModel):
    detail: str
    errors: List[ValidationErrorDetail]
