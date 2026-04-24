"""
Repository layer — all database access lives here.
Controllers and business logic never touch SQLAlchemy directly.
"""
from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.encryption import encrypt_field, decrypt_field
from app.core.security import hash_password
from app.infrastructure.database.models import User, Policy, Calculation, PremiumFrequency


# ─────────────────────────────────────────────────────────────
# User Repository
# ─────────────────────────────────────────────────────────────

class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, username: str, email: str, password: str, name: Optional[str] = None, dob: Optional[str] = None, mobile: Optional[str] = None) -> User:
        user = User(
            username=username,
            email=email,
            hashed_password=hash_password(password),
            # Sensitive PII encrypted before storage — never stored in plaintext
            name_encrypted=encrypt_field(name) if name else None,
            dob_encrypted=encrypt_field(dob) if dob else None,
            mobile_encrypted=encrypt_field(mobile) if mobile else None,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def get_by_username(self, username: str) -> Optional[User]:
        return self.db.query(User).filter(User.username == username).first()

    def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_decrypted_pii(self, user: User) -> dict:
        """Decrypt PII fields for authorised access. Never call in logging paths."""
        return {
            "name": decrypt_field(user.name_encrypted) if user.name_encrypted else None,
            "dob": decrypt_field(user.dob_encrypted) if user.dob_encrypted else None,
            "mobile": decrypt_field(user.mobile_encrypted) if user.mobile_encrypted else None,
        }


# ─────────────────────────────────────────────────────────────
# Policy Repository
# ─────────────────────────────────────────────────────────────

class PolicyRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: uuid.UUID, **policy_data) -> Policy:
        policy = Policy(user_id=user_id, **policy_data)
        self.db.add(policy)
        self.db.commit()
        self.db.refresh(policy)
        return policy

    def get_by_id(self, policy_id: uuid.UUID) -> Optional[Policy]:
        return self.db.query(Policy).filter(Policy.id == policy_id).first()

    def list_by_user(self, user_id: uuid.UUID) -> List[Policy]:
        return self.db.query(Policy).filter(Policy.user_id == user_id).all()


# ─────────────────────────────────────────────────────────────
# Calculation Repository
# ─────────────────────────────────────────────────────────────

class CalculationRepository:
    def __init__(self, db: Session):
        self.db = db

    def bulk_create(self, rows: list) -> None:
        """Insert all illustration rows for a policy in a single transaction."""
        self.db.bulk_save_objects(rows)
        self.db.commit()

    def get_by_policy(self, policy_id: uuid.UUID) -> List[Calculation]:
        return (
            self.db.query(Calculation)
            .filter(Calculation.policy_id == policy_id)
            .order_by(Calculation.policy_year)
            .all()
        )
