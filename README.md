# Benefit Illustration Module

A scalable, secure backend system to generate insurance policy benefit illustrations.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 + FastAPI |
| ORM | SQLAlchemy 2.0 + Alembic |
| Database | PostgreSQL (RDBMS) |
| Auth | JWT (python-jose) + bcrypt |
| PII Encryption | cryptography (Fernet) |
| Testing | pytest |
| API Docs | OpenAPI 3.0 / Swagger UI |

---

## Architecture

```
app/
├── api/
│   ├── deps.py               # JWT auth dependency
│   └── routes/
│       ├── auth.py           # POST /auth/register, /auth/login
│       └── policy.py         # POST /policy/calculate, GET /policy/illustration/{id}
├── core/
│   ├── config.py             # All config from environment — no hardcoded secrets
│   ├── encryption.py         # Fernet field-level encryption for PII
│   └── security.py           # JWT creation/validation, bcrypt password hashing
├── domain/
│   ├── models/
│   │   └── policy.py         # PolicyInput dataclass + all 5 validations
│   └── services/
│       └── calculation_engine.py  # Deterministic illustration engine (ACB, GA, benefits)
├── infrastructure/
│   ├── database/
│   │   ├── models.py         # SQLAlchemy ORM models (User, Policy, Calculation)
│   │   └── session.py        # DB engine + session factory
│   └── repositories/
│       └── repositories.py   # All DB access — controllers never touch ORM directly
├── schemas/
│   └── schemas.py            # Pydantic request/response schemas
└── main.py                   # FastAPI app, routers, CORS, exception handlers

tests/
└── test_calculation_engine.py  # Unit tests: 5 validations + engine correctness
```

---

## Quick Start

### 1. Clone and install

```bash
git clone <repo>
cd benefit_illustration
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env:
#   DATABASE_URL=postgresql://user:password@localhost:5432/benefit_illustration
#   SECRET_KEY=<generate: openssl rand -hex 32>
#   FIELD_ENCRYPTION_KEY=<generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
```

### 3. Run database migrations

```bash
alembic upgrade head
```

### 4. Start the server

```bash
uvicorn app.main:app --reload
```

API docs available at: http://localhost:8000/docs

---

## Running Tests

```bash
pytest tests/ -v
```

Tests cover:
- All 5 input validations (happy path + failure cases)
- ACB age calculation edge cases
- Premium annualisation (yearly / half-yearly / monthly)
- Year-by-year illustration correctness
- Engine extensibility via subclassing
- Excel sample inputs spot-check

---

## API Reference

### Authentication

#### POST /auth/register
```json
{
  "username": "john_doe",
  "email": "john@example.com",
  "password": "securepass123",
  "name": "John Doe",       // stored encrypted
  "dob": "1990-06-15",      // stored encrypted
  "mobile": "9876543210"    // stored encrypted
}
```
Returns: `{ "access_token": "...", "token_type": "bearer" }`

#### POST /auth/login
```json
{ "username": "john_doe", "password": "securepass123" }
```
Returns: `{ "access_token": "...", "token_type": "bearer" }`

---

### Policy Calculation

All policy endpoints require: `Authorization: Bearer <token>`

#### POST /policy/calculate

```json
{
  "dob": "1999-12-12",
  "gender": "M",
  "sum_assured": 1200000,
  "modal_premium": 80000,
  "premium_frequency": "Yearly",
  "policy_term": 18,
  "premium_paying_term": 10
}
```

Returns tabular illustration data (one row per policy year):

```json
{
  "policy_id": "uuid",
  "age_at_entry": 25,
  "annualised_premium": 80000.0,
  "rows": [
    {
      "policy_year": 1,
      "age": 25,
      "annualised_premium": 80000.0,
      "total_premium_paid": 80000.0,
      "guaranteed_additions": 4000.0,
      "cumulative_guaranteed_additions": 4000.0,
      "death_benefit": 1200000.0,
      "survival_benefit": 0.0,
      "maturity_benefit": 0.0,
      "total_benefit": 1200000.0
    }
    // ... rows for years 2–18
  ]
}
```

#### GET /policy/illustration/{policy_id}
Retrieves a previously computed illustration.

---

## Input Validations (all 5)

| # | Field | Rule |
|---|---|---|
| 1 | PPT | 5 ≤ PPT ≤ 10 |
| 1 | PT | 10 ≤ PT ≤ 20 |
| 1 | Premium | ₹10,000 ≤ premium ≤ ₹50,000 |
| 2 | PT vs PPT | PT must be strictly greater than PPT |
| 3 | Frequency | Must be Yearly, Half-Yearly, or Monthly |
| 4 | Sum Assured | ≥ min(10 × annualised premium, ₹50,00,000) |
| 5 | Age (ACB) | 23 ≤ age ≤ 56 |

---

## Security Design

### PII Protection
- `name`, `dob`, `mobile` encrypted with Fernet (AES-128-CBC) before DB insert
- Encryption key loaded from environment — never hardcoded
- Decryption only happens in `UserRepository.get_decrypted_pii()` for authorised access
- Log statements use username/user_id only — no PII ever logged

### Authentication
- Passwords hashed with bcrypt (cost factor 12)
- JWT tokens signed with HS256, expire in 30 minutes (configurable)
- Bearer token required on all policy endpoints

### Secrets Management
- All secrets via environment variables / `.env` file
- `.env` excluded from version control (`.gitignore`)
- Production: use Kubernetes Secrets or AWS Secrets Manager

---

## Scalability

See [SCALABILITY.md](./SCALABILITY.md) for the full bulk processing design, including:
- Queue-based worker pipeline (Celery + Redis)
- Horizontal scaling approach
- Database partitioning and indexing strategy
- Caching design
- Idempotency and retry handling
- Rate limiting design

---

## Database Schema

```
users
  id (UUID PK) | username | email | hashed_password
  name_encrypted | dob_encrypted | mobile_encrypted   ← Fernet encrypted
  is_active | created_at

policies
  id (UUID PK) | user_id (FK→users) | dob | gender
  sum_assured | modal_premium | premium_frequency
  policy_term | premium_paying_term | created_at

calculations
  id (UUID PK) | policy_id (FK→policies) | policy_year | age
  annualised_premium | total_premium_paid | guaranteed_additions
  death_benefit | survival_benefit | maturity_benefit | total_benefit
  created_at
```

Indexes: `users.username`, `users.email`, `policies.user_id`, `calculations.policy_id`
