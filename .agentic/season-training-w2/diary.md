# Diary: Season training database foundation

**Slug**: season-training-w2
**Started**: 2026-09-21
**Checkpoints**: yes
**TDD**: yes
**Current step**: 2

---

## Step 1: Validate workout documents
**Status**: completed
**Commit**: checkpoint commit for this entry
**Files**: `src/koach/dtos/training.py`, `src/koach/dtos/__init__.py`, `tests/unit/test_training_documents.py`
**What**: Added separate closed prescription/performance DTOs, activity-aware validators, exact decimal-string validation, collection limits, and storage dumps that omit null measurements. Recorded a collection-error RED followed by 41 focused passing tests and the full gate.
**Why**: Keep validation independent from persistence, reject coercion at JSON boundaries, and make unknown measurements explicit.
**Deviations**: none

## Step 2: Create the domain schema and migration
**Status**: in_progress
**Commit**: pending
**Files**: pending
**What**: Real-Postgres red/green implementation of models, migration, and isolated tests.
**Why**: Put ownership and history-preservation invariants at the database boundary.
**Deviations**: none
