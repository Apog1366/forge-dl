# DEVELOPMENT_STATUS.md

## Phase 0 Completion

- **Tests Passed**: 37 pytest tests
- **Ruff Findings**: 8 (code quality issues)

## Phase 1 Status

- **Status**: Architecture document completed
- **Location**: ARCHITECTURE.md
- **Implementation Changes**: None yet

## Outstanding Architecture Decisions

1. **HTTP Ranges**: Specify Range bytes=0-0 probe, exact 206/Content-Range validation, safe fallback when server returns 200, and cancellation of outstanding range workers before fallback.

2. **Content Encoding**: Define consistent byte representation for all ranges, including identity encoding, aiohttp automatic decompression behavior, and response validation.

3. **File Integrity**: Specify expected chunk lengths, unique temporary files, flush/fsync, verification, ordered assembly, staging-file finalization, and protection of existing destinations.

4. **Crash Consistency**: Define the exact sequence of writing, syncing, verifying, and committing chunk state to SQLite. Explain recovery from database/file inconsistencies.

5. **Database**: Specify schema versioning, migration, foreign keys, uniqueness constraints, and transaction strategy.

6. **State Transitions**: Provide explicit valid transitions for downloads and chunks, including retries, cancellation, pause, and recovery.

7. **Progress**: Define snapshot versus delta semantics, speed sampling, and retry accounting without double-counting bytes.

8. **Concurrency**: Clarify global request limits versus per-file chunk limits and ensure task scheduling is bounded.

## Next Phase: Phase 2 — Domain Models and Configuration

- **Deliverables**: models.py with Download/Chunk classes
- **Completion Criteria**: All model tests pass

## Development Rule

Every subsequent development phase must:
1. Read both ARCHITECTURE.md and DEVELOPMENT_STATUS.md first
2. Update DEVELOPMENT_STATUS.md before finishing
