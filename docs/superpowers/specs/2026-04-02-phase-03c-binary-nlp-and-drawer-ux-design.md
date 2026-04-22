# Phase 3C Binary NLP And Drawer UX Design

> Status: Drafted from approved brainstorming
> Scope: Phase 1 only
> Focus: Binary NLP result standardization and NLP results drawer UX

## 1. Goal

This phase refocuses the NLP subsystem around a stable binary sentiment flow and upgrades the result viewing experience inside the NLP page. The system should stop attempting to surface a fragile `NEUTRAL` label and instead provide reliable `POSITIVE` / `NEGATIVE` outputs, sortable sentiment scores, and a much easier way to inspect long review analysis results.

This phase does not rebuild `/reports`. It prepares the data contract that the later visualization phase will consume.

## 2. Required Context

- `ARCHITECTURE.md`
  - Section 1: top-level architecture pattern
  - Section 2: tech stack contract
  - Section 4: anti-corruption boundaries
- `API_SPEC.md`
  - Section 0: response envelope
  - Section 4: NLP dispatch module
  - Section 5: reports and visualization contract
- `前端页面设计.md`
  - Section 1: color, radius, spacing, shadow, typography
  - Section 3.4: NLP page
  - Section 4: delivery constraints

## 3. Problem Statement

The current implementation has two separate issues:

1. The NLP path still carries triclass assumptions even though the chosen main analyzer is more suitable for binary polarity decisions.
2. The current drawer UI presents results in a wide table that forces horizontal reading and makes long reviews difficult to inspect.

The combination leads to low trust in the polarity output and high friction when reviewing analysis results.

## 4. Chosen Direction

### 4.1 Binary sentiment only

The business layer should officially use only:

- `POSITIVE`
- `NEGATIVE`

`NEUTRAL` is removed from the business contract in this phase.

### 4.2 Score semantics

`nlp_score` is defined as the positive probability in the range `0.0 ~ 1.0`.

- higher score => more positive
- lower score => more negative

This single definition must be used consistently in:

- analyzer output normalization
- calibration output
- result sorting
- score range filtering
- later reports aggregation

### 4.3 Confidence semantics

`nlp_confidence` remains a separate field and indicates how certain the classifier is about the final binary label. Low confidence should not create a third label. It should remain binary while exposing uncertainty through confidence.

## 5. Target Architecture

The architecture remains unchanged at the system boundary level:

- FastAPI for API delivery
- SQLAlchemy Async for persistence access
- Celery + Redis for async NLP execution
- Vue 3 + Element Plus for the NLP page

Only the NLP business contract and the result-query contract change.

## 6. Binary NLP Flow

The phase 1 NLP flow becomes:

1. Load pending reviews from the database.
2. Run the primary analyzer and obtain binary sentiment probabilities.
3. Apply light calibration only.
4. Extract keywords.
5. Persist binary result fields.
6. Expose result querying with pagination, sorting, and filtering.

In shorthand:

`review text -> binary classifier -> light calibration -> keyword extraction -> persistence -> query API`

## 7. Analyzer And Calibration Design

### 7.1 Primary analyzer

The primary analyzer should return only binary polarity probabilities:

- `POSITIVE`
- `NEGATIVE`

If the raw model returns additional labels, the business layer should normalize them into the binary contract rather than carrying three labels forward.

### 7.2 Calibration responsibility

`calibration.py` must become a light business corrector rather than a label generator.

Allowed responsibilities:

- movie-domain wording adjustment
- star-rating assistance
- contrast sentence micro-adjustment
- low-confidence preservation

Disallowed responsibility:

- inventing a third label

### 7.3 Fallback

SnowNLP remains as a fallback-only path. It must still write the same binary result structure and clearly mark the model source in `nlp_model_version`.

## 8. Review-Level Result Contract

Each analyzed review must continue to provide:

- `id`
- `author`
- `rating_stars`
- `content`
- `nlp_status`
- `nlp_polarity`
- `nlp_score`
- `nlp_confidence`
- `nlp_keywords`
- `nlp_rule_hits`
- `nlp_model_version`
- `nlp_analyzed_at`
- `nlp_error_message`

Notes:

- `nlp_polarity` now has only two valid business values.
- `nlp_score` is always the positive probability.
- `nlp_keywords` and derived keyword stats remain mandatory because phase 2 reports will reuse them.

## 9. Query API Design

### 9.1 Endpoint scope

Phase 1 keeps the NLP result viewing entry inside the NLP page. The existing movie result endpoint should be extended instead of creating a parallel browsing endpoint.

### 9.2 Query parameters

The result query should support:

- `page`
- `page_size`
- `polarity`
- `status`
- `sort_by`
- `sort_order`
- `score_min`
- `score_max`

Recommended defaults:

- `page=1`
- `page_size=10`
- `sort_by=nlp_score`
- `sort_order=desc`

Recommended sortable fields:

- `nlp_score`
- `rating_stars`
- `nlp_analyzed_at`

### 9.3 Response shape

The response should be structured as:

- `movie`
- `filters`
- `summary`
- `reviews`
- `pagination`

`summary` should include:

- total reviews
- done reviews
- pending reviews
- failed reviews
- positive reviews
- negative reviews
- average score
- current job status
- last analyzed time
- keyword statistics
- wordcloud payload

This keeps the NLP drawer usable now and makes the report page easier later.

## 10. Drawer UX Design

### 10.1 Main goal

The drawer must become a readable result browser for long reviews. Users should not need to drag the browser's horizontal scrollbar to understand a single review result.

### 10.2 Chosen layout

The selected layout is:

- status header
- summary metric cards
- filter and sort toolbar
- vertically stacked review result cards
- bottom pagination

The old wide table is not the primary presentation anymore.

### 10.3 Review card structure

Each result card should contain:

1. meta row
   - author
   - star rating
   - polarity tag
   - score
   - confidence
   - analyzed time
2. keyword and model row
   - keyword tags
   - model version
   - optional rule-hit summary
3. content block
   - wrapped text
   - multi-line display
   - expand/collapse for long reviews

### 10.4 Toolbar interactions

The toolbar should provide:

- polarity filter: all / positive / negative
- status filter: all / done / failed / processing
- score band filter
- sort by selector
- sort order selector

Recommended score bands:

- `0.70 ~ 1.00` high positive
- `0.30 ~ 0.70` borderline range
- `0.00 ~ 0.30` high negative

### 10.5 Pagination behavior

The drawer must support standard pagination:

- change page
- keep current filters
- keep current sort rules
- fetch only the current page from backend

## 11. Styling Constraints

The drawer redesign must follow the existing UI design contract:

- use large-radius cards
- prefer whitespace over dividers
- avoid heavy default table borders
- preserve the green success accent already used in the NLP area
- keep the interface readable on narrower widths

## 12. Out Of Scope

This phase explicitly does not include:

- full `/reports` reconstruction
- timeline charts
- triclass sentiment business logic
- LLM adjudication
- crawler changes

## 13. Risks

1. Existing frontend tests may assume a table structure and will need updates.
2. Existing API tests may assume `limit`-only querying and no pagination envelope.
3. Some old summary fields may still mention neutral counts and need removal.
4. If fallback logic still emits triclass-like semantics, it can leak inconsistent data into the binary contract.

## 14. Acceptance Criteria

This phase is complete when all of the following are true:

1. The business layer no longer exposes `NEUTRAL` as a valid polarity.
2. `nlp_score` is consistently treated as positive probability.
3. The result endpoint supports pagination, sorting, and score-range filtering.
4. The drawer no longer relies on a wide table for primary reading.
5. Long review content is readable without horizontal page scrolling.
6. Keyword and wordcloud foundation data are still available for the later visualization phase.
7. Existing async task boundaries remain intact.

## 15. Implementation Order

1. Update binary NLP contract and calibration semantics.
2. Extend result query API with pagination, sorting, and score filters.
3. Update the NLP page API client and state handling.
4. Rebuild the drawer UI around vertical review cards.
5. Run backend and frontend verification for filters, sorting, pagination, and readability.

