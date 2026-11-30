# TickReply SaaS — Architecture Document

> **Branch captured:** `rujula-backend`  
> **Working tree:** clean (no uncommitted changes)  
> **Date:** 2026-11-25  
> Status labels: **IMPLEMENTED** · **PARTIAL** · **STUB** · **MISSING**

---

## 1. Repository Inventory

```
Revora_SaaS_Final/
├── backend/                    FastAPI application
│   ├── app/
│   │   ├── core/               Config, DB, auth utilities, AI, Twilio, email
│   │   ├── models/             SQLAlchemy 2 ORM models (12 files)
│   │   ├── routers/            HTTP route handlers (14 files)
│   │   └── main.py             App factory, lifespan, CORS
│   ├── alembic/                Migration history (10 versions)
│   └── requirements.txt        Python dependencies
├── src/                        React 18 frontend
│   ├── pages/
│   │   ├── marketing/          6 public marketing pages
│   │   ├── auth/               Login, Signup, ForgotPassword, ResetPassword, AdminLogin
│   │   ├── user/               12 authenticated app pages
│   │   └── admin/              Admin panel pages
│   ├── components/             shadcn/ui + custom components
│   ├── lib/                    auth.tsx context, API client
│   └── App.tsx                 Root router (HashRouter)
├── public/                     Static assets, favicon, _redirects
├── docs/                       This document
├── package.json                Frontend deps (Vite 8.2.2, React 18)
└── docker-compose.yml          Postgres 16 dev container
```

**Line counts (approx):** backend ~6 500 LOC Python; frontend ~9 000 LOC TSX/TS.

---

## 2. System Context

```mermaid
C4Context
    title System Context — TickReply SaaS
    Person(user, "Business Owner", "SMB managing Google reviews")
    Person(admin, "Platform Admin", "Revora/TickReply operator")

    System_Boundary(tickreply, "TickReply SaaS") {
        System(web, "React SPA", "Marketing + App + Admin")
        System(api, "FastAPI Backend", "REST API, business logic")
        SystemDb(db, "PostgreSQL 16", "All persistent data")
    }

    System_Ext(gemini, "Google Gemini API", "AI reply generation")
    System_Ext(openai, "OpenAI API", "AI fallback (optional)")
    System_Ext(twilio, "Twilio WhatsApp", "Approval notifications + inbound webhook")
    System_Ext(razorpay, "Razorpay", "INR subscription billing")
    System_Ext(smtp, "SMTP / Gmail", "Transactional email")
    System_Ext(gbp, "Google Business Profile API", "Review sync + reply posting — MISSING")

    Rel(user, web, "HTTPS browser")
    Rel(admin, web, "HTTPS browser")
    Rel(web, api, "REST / JSON")
    Rel(api, db, "asyncpg / SQLAlchemy")
    Rel(api, gemini, "HTTPS (server-side key)")
    Rel(api, openai, "HTTPS (server-side key, optional)")
    Rel(api, twilio, "HTTPS SDK")
    Rel(api, razorpay, "HTTPS SDK")
    Rel(api, smtp, "STARTTLS SMTP")
    Rel(twilio, api, "Webhook POST /api/v1/webhooks/twilio/whatsapp")
    Rel(razorpay, api, "Webhook POST /api/v1/billing/webhook")
    Rel(gbp, api, "NOT CONNECTED")
```

---

## 3. Frontend Architecture

**Status: IMPLEMENTED** (marketing + app shell) | **STUB** (GoogleProfile page)

| Concern | Choice | File |
|---------|--------|------|
| Framework | React 18.3 | `package.json:53` |
| Build | Vite 8.2.2 + SWC | `package.json:86` |
| Router | HashRouter | `src/App.tsx:62` |
| State (server) | TanStack Query v5 | `package.json:44` |
| UI components | shadcn/ui (Radix UI) | `src/components/ui/` |
| Styling | TailwindCSS 3.4 | `package.json:83` |
| Forms | react-hook-form + zod | `package.json:56,64` |
| Auth storage | JWT in `localStorage` / `sessionStorage` | `src/lib/auth.tsx` |

### Route Map

```mermaid
graph LR
    subgraph Marketing["Marketing (public)"]
        R1["/"] --> Home
        R2["/how-it-works"] --> HowItWorks
        R3["/features"] --> Features
        R4["/who-its-for"] --> WhoItsFor
        R5["/about"] --> About
        R6["/contact"] --> Contact
    end
    subgraph Auth["Auth (public-only)"]
        R7["/login"]
        R8["/signup"]
        R9["/forgot-password"]
        R10["/reset-password"]
        R11["/admin/login"]
    end
    subgraph App["/app/* (ProtectedRoute)"]
        R12["/app"] --> Overview
        R13["/app/reviews"] --> Reviews
        R14["/app/locations"] --> Locations
        R15["/app/ai-replies"] --> AIReplies
        R16["/app/analytics"] --> Analytics
        R17["/app/billing"] --> Billing
        R18["/app/google-profile"] --> GoogleProfile_STUB
        R19["/app/whatsapp"] --> WhatsAppSettings
        R20["/app/alerts"] --> Alerts
        R21["/app/offers"] --> Offers
        R22["/app/settings"] --> Settings
        R23["/app/support"] --> Support
    end
    subgraph Admin["/admin/* (adminOnly)"]
        R24["/admin"] --> AdminOverview
        R25["/admin/users"] --> AdminUsers
        R26["/admin/payments"] --> AdminPayments
        R27["...10 more admin pages"]
    end
```

**Note:** The `GoogleProfile` page (`src/pages/user/GoogleProfile.tsx`) is a stub — the backend has no GBP OAuth endpoint to connect to.

---

## 4. Backend Architecture

**Status: IMPLEMENTED**

| Concern | Choice | Reference |
|---------|--------|-----------|
| Framework | FastAPI 0.115+ | `backend/requirements.txt` |
| ASGI server | Uvicorn | `backend/requirements.txt` |
| ORM | SQLAlchemy 2 async | `backend/app/core/database.py` |
| Migrations | Alembic (10 versions) + startup DDL patching | `backend/alembic/versions/`, `backend/app/main.py:36-77` |
| Validation | Pydantic v2 / pydantic-settings | `backend/app/core/config.py` |
| Auth | JWT HS256, `python-jose`, `passlib[bcrypt]` | `backend/app/core/security.py` |
| AI | Gemini primary, OpenAI fallback, template fallback | `backend/app/core/ai.py` |
| WhatsApp | Twilio SDK, inbound webhook workflow | `backend/app/core/whatsapp_workflow.py` |
| Billing | Razorpay (INR) | `backend/app/core/razorpay_client.py` |
| Email | SMTP (optional); console-mode in dev | `backend/app/core/email.py` |

### API Endpoint Summary

| Router | Prefix | Auth | Notes |
|--------|--------|------|-------|
| health | `/api/v1/health` | None | Liveness check |
| auth | `/api/v1/auth/*` | Mixed | OTP, JWT, profile, soft-delete |
| plans | `/api/v1/plans` | None | Public plan listing |
| coupons | `/api/v1/coupons/*` | Bearer | Validate & manage coupons |
| billing | `/api/v1/billing/*` | Bearer (webhook: none) | Razorpay order/verify/invoices |
| offers | `/api/v1/offers` | Bearer | Business promotional offers |
| support | `/api/v1/support/*` | Bearer | Support ticket CRUD |
| locations | `/api/v1/locations/*` | Bearer | Location CRUD, tenant-scoped |
| settings | `/api/v1/settings/*` | Bearer | AI, WhatsApp, business config |
| reviews | `/api/v1/reviews/*` | Bearer | Review CRUD, bulk action, AI regenerate |
| analytics | `/api/v1/analytics/*` | Bearer | Overview stats |
| admin | `/api/v1/admin/*` | Bearer + is_admin | Super-admin oversight |
| webhooks | `/api/v1/webhooks/twilio/whatsapp` | Twilio signature | YES/EDIT/SKIP inbound |

---

## 5. Data Model

**Status: IMPLEMENTED**

```mermaid
erDiagram
    users {
        int id PK
        str email UK
        str hashed_password
        str role
        bool is_active
        str current_plan_slug
        str subscription_status
        str billing_cycle
        datetime subscription_renews_at
    }
    businesses {
        int id PK
        int user_id FK
        str name
        str google_place_id
        bool is_active
    }
    locations {
        int id PK
        int business_id FK
        str name
        str address
        str phone
        bool is_active
    }
    reviews {
        int id PK
        int location_id FK
        int business_id FK
        str reviewer_name
        int rating
        str text
        str sentiment
        str ai_draft
        str user_action
        str reply_status
        str whatsapp_action
        str action_status
        str google_posting_status
        str ai_engine
        str ai_model
        float sentiment_score
    }
    ai_settings {
        int id PK
        int business_id FK
        str tone
        str language_preference
        str auto_reply_mode
        str custom_instructions
    }
    whatsapp_settings {
        int id PK
        int business_id FK
        str phone_number
        bool enabled
        str alert_template
    }
    whatsapp_review_alerts {
        int id PK
        int review_id FK
        int business_id FK
        str status
        str phone_number_hash
    }
    subscription_plans {
        int id PK
        str slug UK
        str name
        int price_monthly_paise
        int price_yearly_paise
        int max_locations
        int max_reviews_per_month
    }
    billing_invoices {
        int id PK
        int user_id FK
        str plan_slug
        str status
        str razorpay_order_id
        str razorpay_payment_id
        int amount_paise
        datetime paid_at
    }
    coupons {
        int id PK
        str code UK
        int discount_percent
        bool is_active
        datetime expires_at
    }
    support_tickets {
        int id PK
        int user_id FK
        str subject
        str body
        str status
    }
    offers {
        int id PK
        int business_id FK
        str title
        str description
        bool is_active
    }

    users ||--o{ businesses : "owns"
    businesses ||--o{ locations : "has"
    locations ||--o{ reviews : "receives"
    businesses ||--o{ reviews : "scoped to"
    businesses ||--o{ ai_settings : "configures"
    businesses ||--o{ whatsapp_settings : "configures"
    reviews ||--o{ whatsapp_review_alerts : "triggers"
    users ||--o{ billing_invoices : "pays"
    businesses ||--o{ offers : "publishes"
    users ||--o{ support_tickets : "opens"
```

**Tenant isolation:** application-layer only via `business_id` / `location_id` FK filters. No PostgreSQL row-level security (RLS). **MISSING**

---

## 6. Authentication & Security

**Status: PARTIAL** (JWT flow works; several hardened items missing)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as /auth router
    participant DB as PostgreSQL
    participant OTP as OTP_CACHE (in-memory)

    C->>A: POST /auth/send-otp {email}
    A->>OTP: store 6-digit OTP
    A-->>C: 200 {otp_demo: "123456"}  ⚠ OTP in response
    C->>A: POST /auth/verify-otp {email, otp}
    A->>OTP: match & clear
    A-->>C: 200 {verified: true}
    C->>A: POST /auth/signup / /auth/login
    A->>DB: load user, verify bcrypt hash
    A-->>C: 200 {access_token: "<JWT>"}
    C->>A: GET /auth/me  [Authorization: Bearer <JWT>]
    A->>DB: SELECT users JOIN businesses (selectinload)
    A-->>C: 200 UserWithBusinesses
```

| Item | Status | Detail |
|------|--------|--------|
| JWT algorithm | IMPLEMENTED | HS256, 24 h expiry — `backend/app/core/config.py:17` |
| Token storage | IMPLEMENTED | `localStorage` (remember me) or `sessionStorage` — `src/lib/auth.tsx` |
| OTP flow | IMPLEMENTED | In-memory `OTP_CACHE = {}` — `backend/app/routers/auth.py:33` |
| **OTP in response** | **⚠ SECURITY HOLE** | `otp_demo` field returned on every `/send-otp` — `auth.py:111,129` |
| Development admin seed | PARTIAL | `ensure_development_admin` on every non-prod startup — `bootstrap.py` |
| Hardcoded dev secrets | PARTIAL | `SECRET_KEY`, `ADMIN_PASSWORD` defaults checked at prod startup — `config.py:84-91` |
| Rate limiting | **MISSING** | No `slowapi` or middleware; auth endpoints fully open |
| Account deletion | PARTIAL | Soft-delete (`is_active=False`) only; no data erasure — `auth.py:426-436` |
| OpenAPI docs auth | **MISSING** | `/api/v1/docs` publicly accessible — `main.py:89` |
| CORS | PARTIAL | Allowlist + localhost regex; must be locked for production — `main.py:131-138` |

---

## 7. Core Flows

### 7a. Review Ingestion & AI Generation

```mermaid
flowchart TD
    A[User POSTs review data\nPOST /api/v1/reviews] --> B[Save Review row\naction_status=WAITING]
    B --> C{AI settings loaded?}
    C -->|Yes| D[Call Gemini API\ncore/ai.py]
    C -->|No| E[Template fallback]
    D -->|Success| F[Store ai_draft, ai_engine, ai_model]
    D -->|Fail| G{OPENAI_API_KEY set?}
    G -->|Yes| H[Call OpenAI API]
    G -->|No| E
    H --> F
    F --> I[POST /api/v1/settings/whatsapp/test\nsend WhatsApp alert]
    I --> J[WhatsAppReviewAlert row\nstatus=OPEN]
    J --> K[Twilio sends template message\nto business owner]
```

### 7b. WhatsApp YES / EDIT / SKIP Approval Flow

```mermaid
sequenceDiagram
    participant T as Twilio
    participant W as /webhooks/twilio/whatsapp
    participant WF as whatsapp_workflow.py
    participant DB as PostgreSQL

    T->>W: POST inbound (YES / EDIT / SKIP button tap)
    W->>W: Validate X-Twilio-Signature
    W->>WF: process_inbound_message(session, from_number, body, button_payload)
    WF->>DB: SELECT alert WHERE phone_hash matches & status=OPEN
    WF->>DB: SELECT review linked to alert
    alt YES
        WF->>DB: UPDATE review SET action_status=APPROVED, whatsapp_action=YES
        WF->>DB: UPDATE alert SET status=CONSUMED_YES
        Note over WF,DB: google_posting_status stays NOT_CONNECTED
    else EDIT (button press)
        WF->>DB: UPDATE alert SET status=EDITING
        WF-->>T: Reply "Send your revised reply text"
    else EDIT (follow-up text)
        WF->>DB: UPDATE review SET final_reply_text=body, action_status=EDITED
        WF->>DB: UPDATE alert SET status=CONSUMED_EDIT
    else SKIP
        WF->>DB: UPDATE review SET action_status=SKIPPED
        WF->>DB: UPDATE alert SET status=CONSUMED_SKIP
    end
    W-->>T: 200 TwiML response
```

### 7c. Billing Flow (Razorpay)

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant RZP as Razorpay

    U->>FE: Choose plan
    FE->>API: POST /api/v1/billing/razorpay/order
    API->>RZP: orders.create(amount_paise, currency=INR)
    RZP-->>API: {order_id, amount}
    API-->>FE: {order_id, key_id, amount}
    FE->>RZP: Razorpay checkout modal
    RZP-->>FE: {payment_id, signature}
    FE->>API: POST /api/v1/billing/razorpay/verify
    API->>API: HMAC signature check
    API->>DB: UPDATE billing_invoices, users.subscription_status
    API-->>FE: 200 {success: true}
    RZP->>API: Webhook POST /api/v1/billing/webhook (async confirmation)
```

---

## 8. Reliability & Observability

**Status: MISSING / STUB**

| Item | Status | Notes |
|------|--------|-------|
| Structured logging | **MISSING** | Standard `print()` / `logging`; no JSON logs, no correlation IDs |
| Metrics | **MISSING** | No Prometheus, no StatsD |
| Distributed tracing | **MISSING** | No OpenTelemetry |
| Task queue / retries | **MISSING** | All AI and Twilio calls are synchronous in the request path |
| Database connection pool | PARTIAL | SQLAlchemy async engine; pool size unconfigured |
| Health endpoint | IMPLEMENTED | `GET /api/v1/health` — `backend/app/routers/health.py` |
| CI/CD pipeline | **MISSING** | No `.github/workflows/`, no `netlify.toml` CI config |
| Tests | **STUB** | 1 Vitest stub (`src/test/`); `verify_*.py` acceptance scripts only |
| Rate limiting | **MISSING** | No `slowapi`; auth endpoints open to brute force |

---

## 9. Privacy & Data Handling

**Status: PARTIAL**

| Item | Status | Notes |
|------|--------|-------|
| PII in transit | IMPLEMENTED | HTTPS assumed; CORS + JWT auth |
| PII at rest | PARTIAL | No field-level encryption; password bcrypt-hashed |
| Data retention policy | **MISSING** | No scheduled purge, no soft-delete cascade |
| DPDP Act 2023 compliance | **MISSING** (backend) | Privacy Policy page exists in `marketing-static` branch only |
| Audit log | PARTIAL | `whatsapp_action`, `action_status` on Review; no separate audit table |
| Data export / erasure | **MISSING** | Account deletion is soft (`is_active=False`); no erasure endpoint |
| Secret management | PARTIAL | Env-var driven; hardcoded dev defaults flagged at prod startup |
| Sensitive data in logs | PARTIAL | `whatsapp_workflow.py` explicitly avoids logging phone/review text; other modules not audited |
| OTP in API response | **⚠ CRITICAL** | `/auth/send-otp` returns raw OTP in `otp_demo` field (`auth.py:111,129`) — remove before production |

---

## 10. Google Business Profile Gap Analysis

The marketing copy (e.g., `src/pages/marketing/Features.tsx:4`, `Home.tsx:6`) describes full GBP integration. **None of it is implemented** as of this branch.

```mermaid
graph LR
    subgraph Required["Required for GBP Integration"]
        G1[Google OAuth 2.0 login]
        G2[Google token storage & refresh]
        G3[GBP location listing API]
        G4[Review pull / periodic sync]
        G5[Reply posting via GBP API]
        G6[Pub/Sub push notifications]
        G7[Quota & rate-limit handling]
        G8[Token revocation / offboarding]
    end
    subgraph Actual["Actual Code State"]
        A1[Gemini server-side key ✓]
        A2[google_posting_status = NOT_CONNECTED always]
        A3[google_place_id column in businesses table]
        A4[GoogleProfile.tsx stub page]
    end
    G1 -.->|MISSING| A4
    G5 -.->|MISSING| A2
    G3 -.->|MISSING| A3
```

| Feature | Status | Evidence |
|---------|--------|---------|
| Google OAuth | **MISSING** | No OAuth routes anywhere in backend |
| Token storage / encryption | **MISSING** | No `google_tokens` table |
| GBP location listing | **MISSING** | Only `google_place_id` varchar column |
| Review sync (pull) | **MISSING** | Reviews created only via manual `POST /reviews` |
| Reply posting (push) | **MISSING** | `google_posting_status` hardcoded `NOT_CONNECTED` — `review.py:45`, `whatsapp_workflow.py:16` |
| Pub/Sub webhook | **MISSING** | No endpoint or subscription |
| Quota handling | **MISSING** | No rate-limit or retry logic |
| Multi-tenant token isolation | **MISSING** | No per-business OAuth connection model |
| Disconnect / offboarding | **MISSING** | No token revocation |

---

## 11. Prioritised TODO

| Priority | Item | Severity |
|----------|------|----------|
| 🔴 P0 | Remove `otp_demo` from `/auth/send-otp` response | Critical security |
| 🔴 P0 | Restrict or auth-gate `/api/v1/docs` | Information exposure |
| 🔴 P0 | Add rate limiting to auth endpoints (slowapi) | Brute-force risk |
| 🔴 P0 | Move hardcoded dev secrets to env-only (no default strings) | Secret exposure |
| 🟠 P1 | Implement Google OAuth 2.0 + token storage | Core product gap |
| 🟠 P1 | Implement GBP review pull + reply posting | Core product gap |
| 🟠 P1 | Replace in-memory `OTP_CACHE` with Redis or DB-backed store | Stateless reset |
| 🟠 P1 | Add structured logging + request correlation IDs | Observability |
| 🟡 P2 | Implement task queue (Celery/ARQ) for AI + Twilio calls | Reliability |
| 🟡 P2 | Add PostgreSQL RLS for tenant isolation | Defence in depth |
| 🟡 P2 | Implement hard account deletion + data erasure | DPDP compliance |
| 🟡 P2 | Write integration test suite (pytest + real DB) | Quality |
| 🟢 P3 | Add CI/CD pipeline (GitHub Actions + Netlify) | DevOps |
| 🟢 P3 | Prometheus metrics + Grafana dashboard | Observability |
| 🟢 P3 | Vite 8 → `@vitejs/plugin-react-swc` peer-dep alignment | Build stability |

---

## Appendix: Environment Variables

All runtime config is in `backend/app/core/config.py`. Variable names only — never print values.

| Group | Variables |
|-------|-----------|
| Core | `ENVIRONMENT`, `DATABASE_URL`, `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` |
| Admin seed | `ADMIN_EMAIL`, `ADMIN_PASSWORD` |
| Frontend | `FRONTEND_URL` |
| SMTP | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAILS_FROM_EMAIL`, `EMAILS_FROM_NAME` |
| AI | `OPENAI_API_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_TEMPERATURE` |
| Twilio | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_NUMBER`, `TWILIO_CONTENT_SID`, `TWILIO_MESSAGING_SERVICE_SID`, `TWILIO_WEBHOOK_VALIDATE` |
| Razorpay | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` |
| Stripe (unused) | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` |
| CORS | `CORS_ORIGINS` |
