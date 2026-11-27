# QueueLess — Smart Queue Management Platform

<p align="center">
  <strong>Less waiting. Better experiences.</strong>
</p>

<p align="center">
  A queue management platform designed to help businesses manage customer queues digitally and give customers real-time visibility into their waiting experience.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Status-In%20Development-orange" alt="In Development" />
</p>

---

## Overview

**QueueLess** is a smart queue management platform that aims to eliminate unnecessary physical waiting lines.

Businesses will be able to create and manage multiple queues, issue customer tokens, and share public queue links. Customers will be able to join a queue remotely and track their position and estimated waiting time in real time.

The goal is to make queue management simpler for businesses and waiting more predictable for customers.

### The Problem

Traditional queue management often involves:

- Customers physically waiting in long lines.
- Businesses managing queues manually.
- No convenient way to know how many customers are ahead.
- Uncertainty about estimated waiting times.
- Difficulty managing multiple queues.

### The Solution

QueueLess aims to provide:

- Digital queue creation and management.
- Multiple queues for individual businesses.
- Digital customer tokens.
- Public queue links that customers can use to join.
- Real-time queue position and estimated waiting time.
- Isolated business and customer access.

---

## Project Goals

### For Businesses

- Register and manage a business.
- Create multiple queues with custom names.
- Manage customer tokens.
- Add walk-in customers.
- Share individual queue links.
- Monitor queue activity.

### For Customers

- Join a queue through a public link.
- Receive a digital queue token.
- View their current position.
- Track estimated remaining waiting time.
- Follow their queue progress without physically standing in line.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12 |
| API Framework | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2 |
| Database Migrations | Alembic |
| Data Validation | Pydantic |
| Authentication | JWT |
| Password Hashing | Argon2 |
| Email Delivery | AWS SES |
| Testing | Pytest |
| HTTP Testing | HTTPX / FastAPI TestClient |
| Frontend (planned integration) | Next.js, TypeScript, Tailwind CSS |

---

## Architecture

QueueLess follows a layered backend architecture.

```mermaid
flowchart TB
    Client["Frontend / API Client"]
    API["FastAPI Application"]
    Routes["API Routes"]
    Dependencies["Authentication Dependencies"]
    Services["Service Layer"]
    Models["SQLAlchemy Models"]
    DB[("PostgreSQL")]
    Email["AWS SES"]

    Client --> API
    API --> Routes
    Routes --> Dependencies
    Routes --> Services
    Dependencies --> DB
    Services --> Models
    Models --> DB
    Services --> Email
```

### Architecture Responsibilities

| Layer | Responsibility |
|---|---|
| API Routes | HTTP endpoints and request/response handling |
| Dependencies | Authentication, authorization and shared request dependencies |
| Schemas | Request validation and response serialization |
| Services | Application logic and business operations |
| Models | Database table definitions and relationships |
| Database | Persistent application data |

---

## Implemented Features

The following functionality has been implemented in the current backend.

### 1. User Registration

- Register users with their name, email and password.
- Validate registration input.
- Normalize email and name values in the service layer.
- Prevent duplicate email registration.
- Hash passwords before storing them.
- Create an email verification token.
- Store only the SHA-256 hash of the verification token.
- Send verification emails through AWS SES.

### 2. Email Verification

- Verify email addresses using secure random tokens.
- Enforce token expiration.
- Prevent reuse of verification tokens.
- Handle concurrent verification requests.
- Support resending verification emails.
- Apply a resend cooldown.
- Return generic responses for resend requests to reduce account enumeration.

### 3. Authentication

- Authenticate users using email and password.
- Hash passwords using Argon2.
- Issue short-lived JWT access tokens.
- Issue long-lived opaque refresh tokens.
- Store only hashed refresh tokens in PostgreSQL.
- Prevent inactive and unverified users from logging in.

### 4. Access and Refresh Token Management

- Access tokens expire after 15 minutes by default.
- Refresh tokens expire after 7 days by default.
- Refresh tokens are rotated when used.
- Old refresh tokens are invalidated after rotation.
- Refresh-token reuse detection revokes the entire token family.
- JWT token versioning supports invalidating all existing access tokens.

### 5. Session Management

- Logout from the current session.
- Logout from all sessions.
- Blacklist access tokens after logout.
- Revoke refresh-token families.
- Invalidate existing access tokens using token versioning.

### 6. Cookie Security and CSRF Protection

- Refresh tokens are delivered through HttpOnly cookies.
- Cookies use SameSite=Lax.
- Secure cookies are enabled in production.
- Cookie paths are restricted to authentication endpoints.
- Login and refresh endpoints validate the request origin.
- Login and refresh require the `X-Requested-With` header.
- CORS allows only the configured frontend origin.

### 7. Database and Migrations

- PostgreSQL as the primary database.
- SQLAlchemy 2 for database operations.
- Alembic for schema migrations.
- UUID primary keys.
- Database constraints and indexes.
- Transactional operations for sensitive authentication workflows.

### 8. Automated Testing

- Authentication service tests.
- Registration and verification tests.
- Login and logout tests.
- Refresh-token rotation tests.
- Refresh-token reuse detection tests.
- CSRF and CORS tests.
- Database-backed test configuration.

---

## Authentication Flow

The following diagram illustrates the implemented authentication workflow.

```mermaid
flowchart TD
    A["User submits registration"] --> B["Validate registration"]
    B --> C["Hash password"]
    C --> D["Create user and verification token"]
    D --> E["Send verification email"]
    E --> F["User verifies email"]
    F --> G["User logs in"]
    G --> H["Validate credentials"]
    H --> I["Generate access JWT"]
    H --> J["Generate refresh token"]
    I --> K["Return access token"]
    J --> L["Store hashed refresh token"]
    L --> M["Set HttpOnly cookie"]
    K --> N["Access protected endpoints"]
    M --> O["Refresh access token when needed"]
```

## Refresh Token Rotation

Refresh-token rotation protects long-lived sessions against token reuse.

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI
    participant DB as PostgreSQL

    Client->>API: POST /auth/refresh + refresh cookie
    API->>DB: Find and lock refresh token
    DB-->>API: Existing token

    alt Token is valid
        API->>DB: Mark old token as used
        API->>DB: Create replacement token
        API->>DB: Commit transaction
        API-->>Client: New access token + refresh cookie
    else Token was already used
        API->>DB: Revoke entire token family
        API->>DB: Commit revocation
        API-->>Client: 401 Unauthorized
    end
```

## Database Design

The current authentication database contains the following main entities.

```mermaid
erDiagram
    USERS ||--o{ REFRESH_TOKENS : owns
    USERS ||--o{ BLACKLISTED_TOKENS : invalidates
    USERS ||--o{ EMAIL_VERIFICATION_TOKENS : receives
    REFRESH_TOKENS ||--o| REFRESH_TOKENS : replaces

    USERS {
        UUID id PK
        string full_name
        string email UK
        string password_hash
        boolean is_email_verified
        boolean is_active
        integer token_version
        datetime email_verified_at
        datetime created_at
        datetime updated_at
    }

    REFRESH_TOKENS {
        UUID id PK
        UUID user_id FK
        UUID family_id
        string token_hash UK
        datetime expires_at
        datetime used_at
        datetime revoked_at
        UUID replaced_by_id FK
    }

    BLACKLISTED_TOKENS {
        UUID id PK
        UUID user_id FK
        UUID jti UK
        datetime expires_at
    }

    EMAIL_VERIFICATION_TOKENS {
        UUID id PK
        UUID user_id FK
        string token_hash UK
        datetime expires_at
        datetime used_at
    }
```

The database design will expand as business, queue and customer functionality is implemented.

---

## API Endpoints

Base URL:

```text
http://localhost:8000/api/v1
```

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/auth/register` | Register a user |
| POST | `/auth/verify-email` | Verify email address |
| POST | `/auth/resend-verification` | Resend verification email |
| POST | `/auth/login` | Authenticate user |
| POST | `/auth/refresh` | Rotate refresh token and issue a new access token |
| GET | `/auth/me` | Get authenticated user |
| POST | `/auth/logout` | Logout current session |
| POST | `/auth/logout-all` | Logout all sessions |

### API Documentation

FastAPI automatically generates interactive API documentation.

Once the backend is running:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

---

## Project Setup

### Prerequisites

Make sure you have:

- Python 3.12
- PostgreSQL
- Git
- AWS SES credentials and a verified sender email for email delivery

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/QueueLess.git
cd QueueLess
```

### 2. Create a Virtual Environment

```bash
python3.12 -m venv .venv
```

Activate it:

**macOS / Linux**

```bash
source .venv/bin/activate
```

**Windows**

```bash
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the backend root directory.

```env
# Application
APP_NAME=QueueLess API
APP_VERSION=0.1.0
ENVIRONMENT=development
DEBUG=true
API_PREFIX=/api/v1

# Database
DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/queueless
TEST_DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/queueless_test

# Frontend
FRONTEND_URL=http://localhost:3000

# Authentication
JWT_SECRET_KEY=replace_with_a_random_secret_of_at_least_32_characters
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

# Email Verification
EMAIL_VERIFICATION_EXPIRE_MINUTES=30
EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS=60

# AWS SES
AWS_REGION=ap-south-1
AWS_ACCESS_KEY_ID=your_aws_access_key
AWS_SECRET_ACCESS_KEY=your_aws_secret_key
SES_SENDER_EMAIL=your_verified_sender@example.com
```

**Important:** Replace all placeholder values with your own configuration. Never commit `.env`, AWS credentials or production secrets to GitHub.

### 5. Create PostgreSQL Databases

Create the application and test databases:

```sql
CREATE DATABASE queueless;
CREATE DATABASE queueless_test;
```

Make sure the PostgreSQL user has the required permissions.

### 6. Run Database Migrations

```bash
alembic upgrade head
```

### 7. Start the Backend

```bash
uvicorn main:app --reload
```

The API should now be available at:

```text
http://localhost:8000
```

---

## Running Tests

Run the complete test suite:

```bash
python -m pytest -v
```

Run a specific test module:

```bash
python -m pytest tests/test_auth_login.py -v
```

The test configuration uses a separate PostgreSQL test database.

**Important:** Never configure the test database URL to point to your development or production database.

---

## Environment and Security Notes

- Use a strong, randomly generated JWT secret.
- Keep environment variables and credentials outside version control.
- Use HTTPS in production.
- Set `ENVIRONMENT=production` and `DEBUG=false` in production.
- Use a secure cookie configuration in production.
- Configure the frontend origin correctly.
- Prefer AWS IAM roles or workload identity over long-lived AWS access keys when supported by the hosting environment.
- Configure rate limiting and broader abuse protection before exposing public authentication endpoints to production traffic.

---

## Roadmap

The following are planned areas of development, not claims about currently implemented functionality.

- [ ] Business registration and management.
- [ ] Multiple queues per business.
- [ ] Queue creation and customization.
- [ ] Digital customer tokens.
- [ ] Public queue links.
- [ ] Customer queue joining.
- [ ] Real-time queue position updates.
- [ ] Estimated waiting time calculation.
- [ ] Walk-in customer management.
- [ ] Business dashboard.
- [ ] Customer ticket and tracking interface.
- [ ] Next.js frontend integration.
- [ ] Authentication rate limiting and abuse protection.
- [ ] Production deployment and monitoring.

---

## Contributing

Contributions, suggestions and improvements are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Make your changes.
4. Add or update tests.
5. Open a pull request.

Example:

```bash
git checkout -b feature/your-feature-name
```

---

## Developer

**Ali Arham Mujahid**

- LinkedIn: [Ali Arham Mujahid](https://www.linkedin.com/in/ali-arham-mujahid/)
- GitHub: [GitHub Profile](https://github.com/aliarham13)

---

## License

A license has not yet been selected for this project. All rights and permissions remain with the copyright holder unless a license is added.

---

<p align="center">
  <strong>QueueLess — Less waiting. Better experiences.</strong>
</p>
