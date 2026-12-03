# QueueLess — Smart Queue Management Platform

\<p align="center">   \<strong>Less waiting. Better experiences.\</strong> \</p>

\<p align="center">   A digital queue management platform that helps businesses manage customer queues and gives customers real-time visibility into their waiting experience. \</p>

\<p align="center">   \<img src="[https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white](https://img.shields.io/badge/Python-3.12-blue?logo=python\&logoColor=white)" alt="Python 3.12" />   \<img src="[https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi\&logoColor=white)" alt="FastAPI" />   \<img src="[https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql\&logoColor=white)" alt="PostgreSQL" />   \<img src="[https://img.shields.io/badge/SQLAlchemy-2-red?logo=sqlalchemy&logoColor=white](https://img.shields.io/badge/SQLAlchemy-2-red?logo=sqlalchemy\&logoColor=white)" alt="SQLAlchemy" />   \<img src="[https://img.shields.io/badge/Tests-321%20Passed-success](https://img.shields.io/badge/Tests-321%20Passed-success)" alt="321 Tests Passed" />   \<img src="[https://img.shields.io/badge/Backend-MVP%20Complete-success](https://img.shields.io/badge/Backend-MVP%20Complete-success)" alt="Backend MVP Complete" /> \</p>

---

## Overview

**QueueLess** is a smart queue management platform designed to reduce unnecessary physical waiting and make queue management simpler for businesses.

Businesses can create and manage multiple queues, configure operating schedules, issue tokens, manage walk-in customers, and share public queue links.

Customers can access a public queue, complete the supported verification process, join remotely, receive a digital ticket, and track their queue position and estimated waiting time in real time.

QueueLess provides separate experiences for business users and customers while enforcing business-level data isolation and customer ticket ownership.

### The Problem

Traditional queue management often involves:

- Customers physically waiting in long lines.
- Businesses managing queues manually.
- No convenient way to know how many customers are ahead.
- Uncertainty about estimated waiting times.
- Difficulty managing multiple queues.
- Limited visibility into queue activity and history.

### The Solution

QueueLess provides:

- Digital queue creation and management.
- Multiple queues for individual businesses.
- Recurring and one-time queue schedules.
- Digital customer tokens.
- Walk-in token management.
- Public queue links.
- Online customer queue joining.
- Digital customer tickets.
- Real-time queue position and estimated waiting time.
- WebSocket-based queue updates.
- Queue pause, resume, deactivation, and revocation controls.
- Historical queue and audit information.
- Business and customer data isolation.

---

## Project Status

\<badge color="success">Backend MVP Complete\</badge>

The backend MVP has been implemented and verified using PostgreSQL.

**Latest reported verification:**

- 321 tests passed.
- 0 tests failed.
- Alembic reports no schema drift.
- Current Alembic revision: `544a46f0cbc8`.

The frontend design system and initial UI screens have been created in Stitch. Frontend implementation and integration with the backend are the next development steps.

---

## Core Features

### 1. Authentication and Account Management

- User registration with name, email, and password.
- Input validation and duplicate email prevention.
- Password hashing using Argon2.
- Email verification through AWS SES.
- Secure verification tokens stored as hashes.
- Verification token expiration.
- Resending verification emails with cooldown protection.
- Login using email and password.
- Short-lived JWT access tokens.
- Opaque refresh tokens.
- Refresh-token rotation.
- Refresh-token reuse detection.
- Logout from the current session.
- Logout from all sessions.
- Access-token invalidation through token versioning.
- HttpOnly refresh-token cookies.
- CSRF and request-origin protection.

### 2. Business Management

- Business registration and ownership association.
- Business profile management.
- Business-specific data isolation.
- Business ownership authorization.
- Protection against unauthorized access to other businesses.

### 3. Queue Management

- Multiple queues per business.
- Queue creation and configuration.
- Queue name and description management.
- Queue-to-schedule association.
- Queue activation and deactivation.
- Queue pause and resume.
- Queue revocation.
- Queue lifecycle validation.
- Historical queue data preservation.

### 4. Scheduling

- Recurring queue schedules.
- One-time queue schedules.
- Timezone-aware scheduling.
- Effective start and end dates.
- Weekday configuration.
- Schedule activation and expiration handling.
- Upcoming queue session generation.
- Duplicate session prevention.
- Idempotent scheduling operations.
- Concurrency-safe session generation.

### 5. Token Management

- Digital token generation.
- Unique token numbering within the relevant queue.
- Walk-in customer token creation.
- Queue token management.
- Calling the next token.
- Recalling tokens.
- Serving and completing tokens.
- Skipping and cancelling tokens.
- Token status management.
- Concurrency protection for token operations.

### 6. Customer Identity and Online Queue Joining

- Customer identity and verification flow.
- Email-based verification through the existing email delivery integration.
- Public queue access through shared links.
- Online queue joining.
- Customer-specific tickets.
- Ticket status and history.
- Customer ownership validation.
- Protection against accessing another customer's tickets.
- Business-level and queue-level access restrictions.

**Verification limitation:** Pakistani SMS OTP is not currently enabled. Customer verification uses the implemented email verification flow through AWS SES. SMS support requires an approved provider integration and its credentials.

### 7. Customer Tickets and Live Tracking

- Digital customer tickets.
- Token number and ticket status.
- Current queue position.
- Number of customers ahead.
- Estimated waiting time when sufficient data is available.
- Relevant ticket timestamps.
- Ticket completion and cancellation states.
- Historical ticket access where authorized.

### 8. Real-Time Queue Updates

- WebSocket-based queue updates.
- Live token status changes.
- Queue position updates.
- Estimated waiting time updates.
- Queue pause and resume notifications.
- Queue completion and lifecycle updates.
- Connection and authorization handling.
- Business and customer access isolation.

### 9. Queue Lifecycle Management

QueueLess preserves historical records when queues change their lifecycle state.

Supported lifecycle operations include:

- Active.
- Paused.
- Resumed.
- Deactivated.
- Revoked.

Paused queues preserve their existing records. Deactivated and revoked queues cannot be used for normal active operations.

Revocation is irreversible through the normal MVP APIs.

Business users can inspect historical queue, customer, and token information where authorized, without using closed queues for active operations.

### 10. Audit History

- Transactional audit logging.
- Business-level audit history.
- Actor attribution for supported operations.
- User, customer, and system actor types.
- Entity and action tracking.
- JSONB details.
- Newest-first ordering.
- Pagination.
- Action filtering.
- Entity type and entity ID filtering.
- Date filtering.
- Business-level audit isolation.
- Permanent audit record retention.

Audit records are protected against normal SQLAlchemy ORM update and delete operations. Direct SQL modifications are outside the current ORM event protection.

### 11. Security and Data Isolation

- Authentication and authorization enforcement.
- Business ownership validation.
- Business-level tenant isolation.
- Customer ticket ownership validation.
- Protected public queue access.
- CSRF protection.
- CORS origin restrictions.
- Secure refresh-token handling.
- Password hashing.
- Verification token hashing.
- Database constraints and foreign keys.
- Transaction-safe operations.
- Concurrency protection for critical queue and token operations.

---

## Technology Stack

| Layer                   | Technology                    |
| ----------------------- | ----------------------------- |
| Backend Language        | Python 3.12                   |
| API Framework           | FastAPI                       |
| Database                | PostgreSQL                    |
| ORM                     | SQLAlchemy 2                  |
| Database Migrations     | Alembic                       |
| Data Validation         | Pydantic                      |
| Authentication          | JWT and opaque refresh tokens |
| Password Hashing        | Argon2                        |
| Email Delivery          | AWS SES                       |
| Real-Time Communication | WebSockets                    |
| Testing                 | Pytest                        |
| HTTP Testing            | HTTPX / FastAPI TestClient    |
| Frontend                | Next.js                       |
| Frontend Language       | TypeScript                    |
| Styling                 | Tailwind CSS                  |
| UI/UX Design            | Stitch                        |

---

## Architecture

QueueLess follows the existing layered backend architecture, separating API handling, application logic, database models, and external integrations.

```mermaid
flowchart TB
    Client["Next.js Frontend / API Client"]

    API["FastAPI Application"]

    Routes["API Routes"]
    Dependencies["Authentication and Authorization"]
    Schemas["Pydantic Schemas"]
    Services["Service Layer"]

    Models["SQLAlchemy Models"]
    DB[("PostgreSQL")]

    Email["AWS SES"]
    Realtime["WebSocket Connections"]
    Scheduler["Existing Scheduling Process"]

    Client --> API
    API --> Routes
    Routes --> Dependencies
    Routes --> Schemas
    Routes --> Services

    Services --> Models
    Models --> DB

    Services --> Email
    Services --> Realtime
    Scheduler --> Services
```

### Architecture Responsibilities

| Layer        | Responsibility                                                 |
| ------------ | -------------------------------------------------------------- |
| API Routes   | HTTP endpoints and request/response handling                   |
| Dependencies | Authentication, authorization, and shared request dependencies |
| Schemas      | Request validation and response serialization                  |
| Services     | Application logic and business operations                      |
| Models       | Database table definitions and relationships                   |
| Database     | Persistent application data                                    |
| WebSockets   | Real-time queue communication                                  |
| Scheduling   | Recurring and one-time queue session generation                |
| AWS SES      | Email delivery and verification                                |

---

## Database and Migrations

QueueLess uses PostgreSQL as its primary database.

The database implementation includes:

- UUID primary keys.
- Common creation and update timestamps.
- SQLAlchemy model relationships.
- Foreign-key constraints.
- Unique constraints.
- Database indexes.
- JSONB audit details.
- Transactional operations.
- Business-level data isolation.
- Historical record preservation.

Alembic manages database schema changes.

**Current reported migration head:**

`544a46f0cbc8`

The latest verification reported no schema drift using `alembic check`.

### Database Migration Commands

Apply all migrations:

```bash
alembic upgrade head
```

Check whether model changes require a migration:

```bash
alembic check
```

Generate a migration after updating SQLAlchemy models:

```bash
alembic revision --autogenerate -m "describe_schema_change"
```

Review every generated migration before applying it.

---

## API

Base API prefix:

```text
http://localhost:8000/api/v1
```

### Authentication Endpoints

| Method | Endpoint                    | Description                                       |
| ------ | --------------------------- | ------------------------------------------------- |
| POST   | `/auth/register`            | Register a user                                   |
| POST   | `/auth/verify-email`        | Verify email address                              |
| POST   | `/auth/resend-verification` | Resend verification email                         |
| POST   | `/auth/login`               | Authenticate user                                 |
| POST   | `/auth/refresh`             | Rotate refresh token and issue a new access token |
| GET    | `/auth/me`                  | Get authenticated user                            |
| POST   | `/auth/logout`              | Logout current session                            |
| POST   | `/auth/logout-all`          | Logout all sessions                               |

### Other API Capabilities

The backend also provides API functionality for:

- Health checks.
- Business management.
- Queue management.
- Queue schedules.
- Queue sessions.
- Token operations.
- Customer identity and verification.
- Public queue access and joining.
- Customer tickets and tracking.
- Audit history.

Audit history endpoint:

```text
GET /api/v1/audit-logs/
```

The exact request parameters and response schemas are defined by the implementation and OpenAPI documentation.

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

- Python 3.12.
- PostgreSQL.
- Git.
- AWS SES configuration and a verified sender email for email delivery.

### 1. Clone the Repository

```bash
git clone https://github.com/aliarham13/QueueLess.git
cd QueueLess
```

### 2. Navigate to the Backend

```bash
cd backend
```

### 3. Create a Virtual Environment

```bash
python3.12 -m venv venv
```

Activate it:

**macOS / Linux**

```bash
source venv/bin/activate
```

**Windows**

```bash
venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the backend root directory.

Use the environment variable names and required values defined by the current backend settings implementation.

At minimum, configure:

- Application environment and debug settings.
- PostgreSQL database connection.
- Test database connection.
- Frontend origin.
- JWT secret and token configuration.
- Email verification configuration.
- AWS SES region and sender configuration.
- AWS credentials or the appropriate AWS identity mechanism.

Never commit `.env`, AWS credentials, JWT secrets, or production secrets to GitHub.

Do not reuse production database credentials for testing.

### 6. Create PostgreSQL Databases

Create the application and test databases:

```sql
CREATE DATABASE queueless;
CREATE DATABASE queueless_test;
```

Make sure the PostgreSQL user has the required permissions.

Configure both database connection strings using the names expected by the backend settings.

### 7. Run Database Migrations

```bash
alembic upgrade head
```

### 8. Start the Backend

```bash
uvicorn main:app --reload
```

The API should now be available at:

```text
http://localhost:8000
```

---

## Running Tests

QueueLess uses Pytest for automated testing and PostgreSQL for database-backed tests.

Run the complete test suite:

```bash
python -m pytest -v
```

The test suite covers:

- Authentication and account management.
- Email verification.
- Business management.
- Queue creation and management.
- Scheduling.
- Token generation and management.
- Customer queue joining.
- Customer tickets and tracking.
- Real-time and queue lifecycle behavior.
- Audit history.
- Authorization and business isolation.
- Database integrity.
- PostgreSQL concurrency behavior.

### Latest Verified Test Results

| Result | Count |
| ------ | ----: |
| Passed |   321 |
| Failed |     0 |

The reported verification was executed against PostgreSQL using:

```bash
cd backend
venv/bin/python -m pytest -v
```

**Important:** The test database must be configured separately. Never point test configuration at a development or production database.

---

## Security Notes

- Use a strong, randomly generated JWT secret.
- Keep environment variables and credentials outside version control.
- Use HTTPS in production.
- Set production environment and debug settings appropriately.
- Enable secure cookie behavior in production.
- Configure the frontend origin correctly.
- Use AWS IAM roles or workload identity instead of long-lived AWS access keys where supported by the hosting environment.
- Keep customer and business data isolated.
- Review authorization rules before exposing public endpoints.
- Configure production monitoring and abuse protection before public launch.

### Audit Protection Limitation

Audit history is protected against normal ORM instance update and delete operations through SQLAlchemy events.

This does not prevent direct SQL modifications or privileged database-level changes. Database-level immutability would require additional database protections.

---

## Frontend Development

The QueueLess backend MVP is complete.

The frontend design system and initial application screens have been created using Stitch.

The frontend will use:

- Next.js.
- TypeScript.
- Tailwind CSS.

The planned frontend experiences include:

### Public Website

- Marketing landing page.
- Product overview.
- Business registration and login.

### Business Application

- Business dashboard.
- Queue listing and management.
- Live queue operations.
- Walk-in token management.
- Queue sharing.
- Schedule management.
- Audit history.
- Account and business settings.

### Customer Application

- Public queue page.
- Customer email verification.
- Queue joining.
- Digital ticket.
- Live queue tracking.
- Ticket completion and queue status screens.

The UI supports Light, Dark, and System themes, with System as the default.

The frontend implementation and API integration are separate from the completed backend.

---

## Current Limitations

- Pakistani SMS OTP is not enabled. Customer verification currently uses email through AWS SES.
- A production SMS provider integration requires an approved provider and credentials.
- Production deployment, hosting, monitoring, and operational configuration remain separate deployment tasks.
- ORM-level audit immutability does not prevent direct SQL modifications.

---

## Roadmap

- [x] Backend authentication and account management.
- [x] Email verification through AWS SES.
- [x] Business management.
- [x] Multiple queue management.
- [x] Recurring and one-time scheduling.
- [x] Token generation and management.
- [x] Walk-in customer token creation.
- [x] Public queue access and online joining.
- [x] Customer tickets and tracking.
- [x] Real-time queue updates.
- [x] Estimated waiting time.
- [x] Queue lifecycle management.
- [x] Audit history.
- [x] Authorization and business data isolation.
- [x] PostgreSQL concurrency protection.
- [x] Backend automated test suite.
- [ ] Complete Next.js frontend implementation.
- [ ] Frontend and backend integration.
- [ ] End-to-end application testing.
- [ ] Production deployment and monitoring.
- [ ] Optional Pakistani SMS verification integration.

---

## Contributing

Contributions, suggestions, and improvements are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Make your changes.
4. Add or update tests.
5. Run the complete test suite.
6. Open a Pull Request.

Example:

```bash
git switch -c feature/your-feature-name
```

---

## Developer

**Ali Arham Mujahid**

- GitHub: [aliarham13](https://github.com/aliarham13)
- LinkedIn: [Ali Arham Mujahid](https://www.linkedin.com/in/ali-arham-mujahid/)

---

## License

A license has not yet been selected for this project.

All rights and permissions remain with the copyright holder unless a license is added.

---

\<p align="center">
&#x20; \<strong>QueueLess — Less waiting. Better experiences.\</strong>
\</p>
