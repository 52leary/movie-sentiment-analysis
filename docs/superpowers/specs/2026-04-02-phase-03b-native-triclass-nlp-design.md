# Phase 03B Native Triclass NLP Upgrade Design

## Overview

Phase 03B upgrades the NLP primary analyzer from a binary transformer plus post-hoc neutral repair into a native Chinese three-class sentiment pipeline that treats `POSITIVE`, `NEUTRAL`, and `NEGATIVE` as first-class model outputs.

The upgrade must preserve the existing `FastAPI + Celery + SQLAlchemy Async + Redis` architecture, keep the asynchronous review-processing workflow, retain the current review/result storage fields, and avoid introducing report or visualization logic into the NLP worker. `SnowNLP` remains available as a fallback analyzer, but it is explicitly downgraded to a resilience path rather than the default classifier.

## Goals

- Switch the primary transformer configuration and runtime behavior to a three-class-first design.
- Ensure `NEUTRAL` can enter the system as a native model output rather than a residual probability.
- Reduce `calibration.py` to lightweight movie-domain calibration instead of sentiment-class manufacturing.
- Preserve current result contracts consumed by the NLP drawer, reports endpoints, and aggregation services.
- Reserve a clean offline path for future transformer fine-tuning and evaluation without affecting online inference.

## Non-Goals

- Replacing Celery with synchronous inference.
- Redesigning `/api/v1/reports` or the frontend report pages.
- Using an LLM as the default sentiment-analysis path.
- Building a full training pipeline in this phase.
- Changing database result-field names that existing consumers already depend on.

## Current Problem Summary

The current system uses a binary-default transformer model and fills `NEUTRAL` through analyzer-side probability repair and rule-layer calibration. That design compresses neutral outputs as review volume grows because the model itself does not robustly emit the neutral class. The current calibration layer also carries too much responsibility for class selection, which makes rule behavior unstable and obscures whether sentiment was model-driven or rule-driven.

## Target Architecture

### 1. Configuration Layer

`backend/app/core/config.py` becomes the source of truth for a three-class transformer configuration. The settings should continue supporting model path replacement and runtime controls, but they must explicitly describe the model as a tri-class analyzer.

Required configuration shape:

- `nlp_analyzer_backend`
- `nlp_transformer_model_name`
- `nlp_transformer_model_type`
- `nlp_transformer_model_version`
- `nlp_transformer_label_map`
- `nlp_transformer_batch_size`
- `nlp_transformer_device`

Design constraints:

- The default configuration should point toward a native three-class model direction.
- `label_map` must be extensible enough to support both hosted model IDs and future local fine-tuned checkpoints.
- Existing runtime controls such as `device` and `batch_size` remain unchanged.
- The config naming should not assume Hugging Face forever; it should still work if the model later becomes a local checkpoint.

### 2. Analyzer Layer

`backend/app/workers/nlp/analyzers/transformer_analyzer.py` becomes a tri-class-first analyzer.

Responsibilities:

- Run the text-classification pipeline.
- Normalize model labels into internal labels: `POSITIVE`, `NEUTRAL`, `NEGATIVE`.
- Defensively handle common output formats such as textual labels and `LABEL_0/1/2`.
- Return a stable `RawSentimentResult`.

Required output:

- `raw_polarity`
- `raw_confidence`
- `raw_probs`

Design rules:

- The main path assumes the model provides three classes directly.
- Missing or malformed output should enter an explicit defensive fallback path.
- The analyzer must not create `NEUTRAL` from leftover probability in the normal path.
- Defensive fallback may produce a safe normalized distribution when model output is unusable, but that must be treated as exception handling, not core behavior.

### 3. Calibration Layer

`backend/app/workers/nlp/calibration.py` is reduced to lightweight business calibration.

Allowed calibration classes:

- Movie-context correction
- Rating-stars assistance
- Lightweight contrast handling
- Low-confidence protection

Behavioral rules:

- Calibration can slightly rebalance probabilities and explain the adjustment.
- Calibration must not act as the primary source of neutral generation.
- Large hard switches from positive or negative into neutral are only acceptable when evidence is unusually strong and explicit.
- The rule layer exists to refine, not replace, classifier decisions.

Required output remains:

- `final_label`
- `final_score`
- `confidence`
- `rule_hits`
- `adjusted_probs`

### 4. Fallback Layer

`backend/app/workers/nlp/analyzers/snownlp_analyzer.py` stays available and `backend/app/workers/nlp/tasks.py` continues to support fallback analyzer construction.

Fallback rules:

- `SnowNLP` is not the preferred analyzer when the transformer is available.
- Fallback must still produce a `RawSentimentResult` that flows through the same calibration and persistence pipeline as the transformer output.
- The result source must be explicit in `nlp_model_version`.

Required source markers:

- Primary model example: `transformer:v2-3class`
- Fallback example: `fallback:snownlp`

### 5. Worker and Persistence Layer

`backend/app/workers/nlp/tasks.py` continues to process review batches asynchronously and persist the same downstream review fields.

Review fields that must remain stable:

- `nlp_polarity`
- `nlp_score`
- `nlp_confidence`
- `nlp_keywords`
- `nlp_rule_hits`
- `nlp_model_version`
- `nlp_analyzed_at`

Processing flow:

1. Normalize review text.
2. Run primary analyzer.
3. If primary analyzer initialization or inference fails, use fallback analyzer.
4. Pass `RawSentimentResult` to calibration.
5. Extract keywords.
6. Persist the calibrated result using the existing review columns.

The worker must not embed report aggregation logic or frontend-specific formatting.

### 6. Service and Reporting Compatibility

`backend/app/services/nlp_results_service.py`, `backend/app/api/routes/nlp.py`, and `backend/app/api/routes/reports.py` should remain contract-compatible with the upgraded sentiment outputs.

Compatibility expectations:

- Review-level results continue exposing the existing NLP fields.
- Movie-level aggregation continues supporting sentiment distribution, keyword statistics, word cloud generation, and representative reviews.
- Existing response envelopes remain unchanged.
- Upgrading the classifier must not require report consumers to branch on analyzer type.

## Data Flow

### Primary Flow

1. API enqueues an NLP analysis job.
2. Celery worker loads the configured transformer analyzer.
3. Analyzer returns native three-class probabilities.
4. Calibration applies lightweight movie-domain adjustments.
5. Review row is updated with final sentiment fields and explicit model version.
6. Existing services and reports consume persisted review data without structural changes.

### Fallback Flow

1. Transformer analyzer cannot initialize or fails during inference.
2. Worker switches to the `SnowNLP` adapter.
3. Adapter produces the same raw-result shape.
4. Calibration and persistence follow the same path as the primary flow.
5. Stored `nlp_model_version` marks the result as fallback-origin.

## Error Handling

- Invalid or incomplete transformer output should be normalized through a defensive fallback branch inside the analyzer instead of crashing the worker for a single malformed response.
- Analyzer construction failure should log a warning and switch to the `SnowNLP` fallback path.
- Per-review inference failures should continue marking that review as `FAILED` without terminating the entire job.
- Offline training and evaluation scripts must fail independently and never block API or worker startup.

## Offline Training and Evaluation Reservation

Phase 03B adds an offline extension seam under `backend/app/workers/nlp/`:

- `train_transformer.py`
- `evaluate_transformer.py`
- `training_data/README.md`

These files define:

- Expected input data format
- Fixed label set: `POSITIVE`, `NEUTRAL`, `NEGATIVE`
- Output checkpoint expectations needed by the online analyzer

They are command-line tooling only and must not be imported into the online processing path unless explicitly requested in a future phase.

## Testing Strategy

Minimum test coverage for this phase:

### Analyzer Tests

- Three-class label mapping works for common output formats.
- Native `NEUTRAL` is accepted directly from model output.
- Malformed or incomplete outputs use the defensive path without relying on leftover neutral probability in the normal path.

### Calibration Tests

- Rules perform lightweight adjustment instead of acting as the dominant classifier.
- Movie-context and rating rules still influence outcomes appropriately.
- Low-confidence protection does not collapse most borderline samples away from neutral.

### Worker Tests

- Primary and fallback analyzers both write the same persisted result structure.
- `nlp_model_version` distinguishes transformer and fallback sources.
- Persisted fields required by reports and drawers remain intact.

### Configuration and Model Tests

- Default NLP config points to a three-class-ready structure.
- New config fields for model type, version, and label mapping are exposed.
- Existing review/task metadata columns remain available.

### Offline Tooling Tests

- Training/evaluation scripts can validate input shape or configuration without importing into the runtime worker path.

## Acceptance Criteria

Phase 03B is complete when all of the following are true:

- The primary analyzer is designed around native three-class output.
- `NEUTRAL` can enter and persist through the system as a model-native label.
- Calibration acts as lightweight business correction instead of neutral synthesis.
- `SnowNLP` remains available as fallback and is clearly marked in stored metadata.
- Existing asynchronous task flow and API envelopes remain intact.
- Result fields still support report aggregation, keyword statistics, word cloud generation, and representative-review selection.
- Focused NLP test suites pass for analyzer, calibration, worker, and model configuration coverage.

## Risks and Follow-Up

- A suitable native Chinese three-class model may not be available in the current environment, in which case configuration and tests can be prepared before real model rollout.
- Without labeled evaluation data, Phase 03B can prove architectural readiness and contract compatibility, but it cannot fully prove real-world neutral-class quality.
- Future quality improvements should come from domain-specific tri-class fine-tuning and evaluation, not from expanding calibration rules into a surrogate classifier.
