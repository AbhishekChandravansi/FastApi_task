"""
Database models.
Sensitive fields (name, dob_encrypted, mobile_encrypted) are stored encrypted via
the encryption utility. Plain values must never be stored or logged directly.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, Integer, Float, DateTime, Boolean, Text, ForeignKey, Enum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


class Base(DeclarativeBase):
    pass


class PremiumFrequency(str, enum.Enum):
    YEARLY = "YEARLY"
    HALF_YEARLY = "HALF-YEARLY"
    MONTHLY = "MONTHLY"
    # YEARLY = "YEARLY"
    # HALF_YEARLY = "HALF_YEARLY"
    # MONTHLY = "MONTHLY"


class User(Base):
    """Auth user. PII fields stored encrypted — never in plaintext."""
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)

    # Sensitive PII — stored encrypted via encrypt_field()
    name_encrypted = Column(String(512), nullable=True)       # customer full name
    dob_encrypted = Column(String(512), nullable=True)        # date of birth
    mobile_encrypted = Column(String(512), nullable=True)     # mobile number

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    policies = relationship("Policy", back_populates="user", lazy="select")


class Policy(Base):
    """Stores policy input parameters for each calculation request."""
    __tablename__ = "policies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    # Policy inputs
    dob = Column(String(10), nullable=False)           # YYYY-MM-DD
    gender = Column(String(1), nullable=False)         # M / F
    sum_assured = Column(Float, nullable=False)
    modal_premium = Column(Float, nullable=False)
    premium_frequency = Column(Enum(PremiumFrequency), nullable=False)
    policy_term = Column(Integer, nullable=False)      # PT
    premium_paying_term = Column(Integer, nullable=False)  # PPT

    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="policies")
    calculations = relationship("Calculation", back_populates="policy", lazy="select")


class Calculation(Base):
    """Stores one illustration row per policy year."""
    __tablename__ = "calculations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    policy_id = Column(UUID(as_uuid=True), ForeignKey("policies.id"), nullable=False, index=True)

    policy_year = Column(Integer, nullable=False)
    age = Column(Integer, nullable=False)
    annualised_premium = Column(Float, nullable=False)
    total_premium_paid = Column(Float, nullable=False)
    death_benefit = Column(Float, nullable=False)
    survival_benefit = Column(Float, nullable=False)
    maturity_benefit = Column(Float, nullable=False)
    guaranteed_additions = Column(Float, nullable=False)
    total_benefit = Column(Float, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    policy = relationship("Policy", back_populates="calculations")
