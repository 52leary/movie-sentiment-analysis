# Phase 01 Setup Design

**Date:** 2026-04-01

**Context**

This document captures the approved design for Phase 01 of the movie sentiment analysis system. The phase goal is to establish the development foundation and deliver a complete static frontend shell while staying within the phase boundary of three development services only: `mysql`, `backend`, and `frontend`.

## Goal

Deliver a runnable Phase 01 workspace that:

- starts through Docker Compose with hot reload for frontend and backend
- creates the core MySQL tables from SQLAlchemy models
- exposes FastAPI mock endpoints that match `API_SPEC.md`
- renders the full Vue 3 static UI skeleton described in `前端页面设计.md` and `前端UI风格报告.md`
- provides screenshot-ready routes for PM review

## Scope Boundaries

### In Scope

- `docker-compose.yml` with `mysql`, `backend`, and `frontend`
- `backend/Dockerfile.dev` and `frontend/Dockerfile.dev`
- bind mounts for local source code into both app containers
- FastAPI app skeleton with async SQLAlchemy setup
- core database models: `Movie`, `Review`, `Task`
- startup-time table creation via `Base.metadata.create_all`
- mock API routes for auth, dashboard, movies, spider, NLP, and reports
- Vue 3 application scaffold with router, layout shell, and static pages
- Element Plus and ECharts based static UI with mock data
- PM-facing instructions for how to inspect the UI locally

### Out of Scope

- Redis, Celery workers, Playwright spider, and NLP execution pipeline
- real JWT auth enforcement
- real database-backed read/write behavior for API routes
- SSE/WebSocket live updates
- Alembic migrations
- production Docker images and deployment hardening

## Chosen Approach

The approved implementation approach is the balanced phase design:

1. keep service scope minimal for Phase 01
2. make backend and frontend directory boundaries future-proof
3. create real database tables now, while returning mock payloads at the API layer
4. build the full visual shell now, while delaying real business logic to later phases

This keeps the phase focused and reviewable without forcing later phases to rewrite the foundation.

## Repository Structure

```text
.
|-- docker-compose.yml
|-- backend/
|   |-- Dockerfile.dev
|   |-- requirements.txt
|   `-- app/
|       |-- main.py
|       |-- core/
|       |   `-- config.py
|       |-- db/
|       |   |-- base.py
|       |   `-- session.py
|       |-- models/
|       |   |-- movie.py
|       |   |-- review.py
|       |   `-- task.py
|       |-- schemas/
|       |   |-- common.py
|       |   |-- auth.py
|       |   |-- dashboard.py
|       |   |-- movies.py
|       |   |-- nlp.py
|       |   `-- reports.py
|       |-- api/
|       |   `-- routes/
|       |       |-- auth.py
|       |       |-- dashboard.py
|       |       |-- movies.py
|       |       |-- spider.py
|       |       |-- nlp.py
|       |       `-- reports.py
|       `-- mock/
|           |-- auth.py
|           |-- dashboard.py
|           |-- movies.py
|           |-- nlp.py
|           `-- reports.py
`-- frontend/
    |-- Dockerfile.dev
    |-- package.json
    |-- vite.config.js
    `-- src/
        |-- main.js
        |-- App.vue
        |-- router/
        |   `-- index.js
        |-- layouts/
        |   `-- AppLayout.vue
        |-- views/
        |   |-- LoginView.vue
        |   |-- DashboardView.vue
        |   |-- MoviesView.vue
        |   |-- NlpView.vue
        |   `-- ReportsView.vue
        |-- components/
        |   |-- layout/
        |   |-- dashboard/
        |   |-- movies/
        |   `-- reports/
        |-- mock/
        |   `-- api.js
        `-- assets/
            `-- styles/
                |-- tokens.scss
                |-- global.scss
                `-- element-overrides.scss
```

## Container and Runtime Design

### Docker Compose

The compose file will define only three services:

- `mysql`
- `backend`
- `frontend`

### MySQL

- based on `mysql:8.0`
- uses a named volume for `/var/lib/mysql`
- exposes `3306`
- seeded only through model-based table creation, not SQL dump scripts

### Backend

- built from `backend/Dockerfile.dev`
- runs `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`
- bind mounts `./backend` into the container working directory
- connects to MySQL through environment variables

### Frontend

- built from `frontend/Dockerfile.dev`
- runs Vite dev server on `0.0.0.0`
- bind mounts `./frontend` into the container working directory
- exposes the dev server for browser review

## Backend Design

### Application Shape

FastAPI will be structured as a small layered app:

- `core` for runtime configuration
- `db` for engine and base setup
- `models` for ORM declarations
- `schemas` for request and response contracts
- `api/routes` for endpoint registration
- `mock` for centralized fake payload producers

### Database Layer

The backend uses async SQLAlchemy so later phases can keep the same foundation.

The initial models are:

#### Movie

- `id`
- `douban_id`
- `title`
- `poster_url`
- `rating`
- `release_year`
- `review_count`
- `spider_status`
- `last_crawled_at`
- `created_at`
- `updated_at`

#### Review

- `id`
- `movie_id`
- `author`
- `content`
- `rating_stars`
- `publish_time`
- `nlp_polarity`
- `nlp_score`
- `created_at`

#### Task

- `id`
- `task_uuid`
- `movie_id`
- `task_type`
- `status`
- `target_url`
- `fetch_count`
- `message`
- `created_at`
- `updated_at`

`Task.task_uuid` exists so later queue integration can return stable external task identifiers without redesigning the table.

### Table Creation Strategy

Phase 01 uses startup-driven table creation:

- application startup opens an async engine connection
- `Base.metadata.create_all` runs against MySQL
- successful startup is later verified by inspecting the created tables from inside the database

This avoids migration overhead while still proving that the schema exists.

### API Behavior

All routes return the standard envelope defined in `API_SPEC.md`:

```json
{
  "code": 200,
  "message": "success",
  "data": {}
}
```

The response bodies will match the documented field names and shapes exactly, but values remain mock data for this phase.

Planned route groups:

- `POST /api/v1/auth/login`
- `GET /api/v1/dashboard/stats`
- `GET /api/v1/dashboard/trend`
- `GET /api/v1/movies`
- `GET /api/v1/movies/{id}/reviews`
- `POST /api/v1/spider/tasks`
- `GET /api/v1/spider/qrcode`
- `GET /api/v1/nlp/jobs`
- `POST /api/v1/nlp/analyze`
- `GET /api/v1/reports/movies/{id}/sentiment`
- `GET /api/v1/reports/movies/{id}/wordcloud`

Mock payload generation will live outside the route handlers so the API surface stays clean and easy to replace later.

## Frontend Design

### Visual Direction

The approved visual direction is option `A`:

- cool light gradient glassmorphism for login
- white sidebar with blue active state
- light gray page background
- rounded white cards with shadow instead of borders
- strong use of the brand blue `#4480F7`
- supporting overview colors `#F5A623`, `#20C997`, and `#8B5CF6`

### Styling Rules

The frontend will implement global style tokens first, then override Element Plus defaults to remove hard borders and enforce:

- card radius in the `12px` to `16px` range
- `box-shadow` based surfaces
- large whitespace between modules
- `Inter`, `Helvetica Neue`, `PingFang SC`, `Microsoft YaHei`, and sans-serif stack

### Route Plan

- `/login`
- `/dashboard`
- `/movies`
- `/nlp`
- `/reports`

The root app uses a shared layout shell for every route except `/login`.

### Page Responsibilities

#### Login

- full-screen gradient background
- centered glass card
- username and password form
- loading button state
- success path routes to dashboard

#### Dashboard

- four colored overview cards
- a trend chart placeholder with mock ECharts data
- supporting summary statistic tiles
- recent movie list in card-style list rows

#### Movies

- action area with "new crawl task" and "manual QR verify"
- a static movie list block with poster, counts, and status
- mock review drawer and append crawl entry points

#### NLP

- overview of processed versus unprocessed counts
- job progress presentation
- primary action for dispatching analysis

#### Reports

- movie selector/info card
- sentiment donut chart
- trend chart
- word cloud

### Frontend Data Strategy

Phase 01 frontend can render from static mock modules, but field names should mirror backend API responses. A thin API layer remains in place so later phases can switch from local mock to backend mock without refactoring view components.

## Data Flow

The Phase 01 flow is intentionally simple:

1. frontend bootstraps route and view state
2. view pulls mock data through a thin data access layer
3. backend mock endpoints exist in parallel for API verification and future integration
4. backend startup creates database tables in MySQL

This preserves the architecture contract that frontend development is not blocked on crawler or NLP readiness.

## Error Handling

Phase 01 error handling focuses on clarity rather than full resilience:

- login form validates required fields and shows loading state
- dialogs and drawers show mock success feedback paths
- backend startup failures expose actionable container logs
- API parsing on frontend consistently expects `code`, `message`, and `data`

## Verification Plan

Phase 01 will be considered ready when the following are demonstrated:

- `docker compose up` starts `mysql`, `backend`, and `frontend`
- MySQL tables for the core models exist
- backend mock endpoints return the agreed JSON envelopes and shapes
- frontend routes render complete static pages
- screenshots are collected for `/login`, `/dashboard`, `/movies`, `/nlp`, and `/reports`
- PM receives short local run instructions for frontend review

## Risks and Mitigations

### Risk: frontend style drifts toward default Element Plus

Mitigation: install tokens and Element overrides before page polish, and avoid default bordered cards and tables.

### Risk: backend mock payloads drift from the API contract

Mitigation: centralize payload definitions and keep schema names aligned with `API_SPEC.md`.

### Risk: startup-time table creation masks future migration needs

Mitigation: explicitly treat `create_all` as a Phase 01-only bootstrap choice and leave migrations for later phases.

## Implementation Handoff

The next step after spec approval is to write a concrete implementation plan for Phase 01 and then execute it. That implementation should preserve the approved service boundary, the approved light visual direction, and the "real tables, mock API, static UI" strategy documented here.
