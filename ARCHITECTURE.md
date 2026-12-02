# Forge-DL Architecture Specification

## 1. Overview

Forge-DL is being redesigned as a robust asynchronous HTTP/HTTPS download manager with **true parallel chunk downloading**. The system will divide large files into independently managed HTTP byte ranges downloaded concurrently while also supporting concurrent downloads of multiple separate files.

## 2. Core Principles

1. **Data Integrity**: Verify checksums and HTTP validators (ETag/Last-Modified)
2. **Reliable Recovery**: Resume after interruptions or restarts
3. **Correct Concurrency**: Global limits on HTTP requests and file operations
4. **Security**: Validate URLs, redirects, and content encoding
5. **Accurate Progress**: Per-chunk and aggregate progress tracking
6. **Performance**: Efficient scheduling and I/O
7. **Maintainability**: Clear separation of concerns

## 3. Domain Models

### Download
```python
@dataclass
class Download:
    id: int                        # Unique identifier
    url: str                       # Source URL
    output_path: Path             # Destination path
    total_bytes: int | None       # Content-Length (may be unknown)
    content_type: str | None      # MIME type from headers
    content_encoding: str | None  # Content-Encoding (gzip, etc.)
    etag: str | None              # Entity tag
    last_modified: str | None      # Last-Modified header
    created_at: int                # Timestamp
    updated_at: int                # Last update timestamp
    status: DownloadStatus        # Current state
    error: str | None             # Last error message
```

### Chunk
```python
@dataclass
class Chunk:
    id: int                        # Unique identifier
    download_id: int               # Parent download
    start_byte: int                # Inclusive start
    end_byte: int                  # Exclusive end
    downloaded_bytes: int          # Bytes received
    temporary_path: Path          # Temp file path
    status: ChunkStatus            # Current state
    error: str | None             # Last error message
    retries: int                   # Retry count
```

### ChunkStatus (Enum)
- `PENDING`: Not started
- `DOWNLOADING`: In progress
- `COMPLETED`: Successfully downloaded
- `FAILED`: Permanent failure
- `CANCELLED`: User cancelled
- `VERIFYING`: Checksum verification
- `VERIFIED`: Passed verification

### DownloadStatus (Enum)
- `PENDING`: Not started
- `DOWNLOADING`: Active
- `COMPLETED`: All chunks done
- `FAILED`: Unrecoverable error
- `PAUSED`: User paused
- `CANCELLED`: User cancelled
- `VERIFYING`: Final verification
- `VERIFIED`: Ready for finalization

## 4. HTTP Transport Layer

### Capability Detection
1. **HEAD Request** (preferred for metadata)
   - Content-Length
   - Accept-Ranges
   - ETag
   - Last-Modified
   - Content-Type
   - Content-Encoding

2. **Fallback to GET** if HEAD fails or returns 405

### Range Support
- If `Accept-Ranges: bytes` in response → range requests supported
- If response is 416 → invalid range
- If server ignores Range header → sequential fallback

### Error Handling
- 200: Full content (may be sequential fallback)
- 206: Partial content
- 416: Invalid range
- 3xx: Follow redirects (with limit)
- 4xx/5xx: Classify as retryable or fatal

## 5. Chunk Planning and Scheduling

### Chunk Strategy
- **Minimum file size**: 1MB before chunking
- **Default chunk size**: 4MB
- **Minimum chunk size**: 1MB
- **No arbitrary maximum chunks** – allow many chunks for large files

### Scheduling Algorithm
1. Calculate optimal chunks based on file size
2. Enforce global HTTP request limit (default: 8 concurrent)
3. Enforce per-file chunk limit (default: 4 concurrent)
4. Use priority queue for chunk scheduling
5. Implement backoff for retries

### Concurrency Control
```python
# Global limits
max_http_requests: int = 8      # Total HTTP connections
max_file_workers: int = 4        # Files per download operation
max_chunk_workers: int = 4       # Chunks per file

# Per-chunk semaphore
chunk_semaphore = asyncio.Semaphore(max_chunk_workers)

# Global HTTP semaphore
http_semaphore = asyncio.Semaphore(max_http_requests)
```

## 6. File Writing Strategy

### Approach: Separate Temporary Files Per Chunk

**Rationale**:
- Simple to implement
- Clear isolation between chunks
- Explicit verification ensures data correctness

**Implementation**:
1. Create unique temp file for each chunk
2. Write chunk data sequentially to temp file
3. Verify checksum (SHA-256) of chunk
4. Concatenate verified chunks to staging file
5. Final file verification
6. Atomic finalization to destination
7. Clean up temp files

**Safety Measures**:
- Unique temporary paths
- Verify Content-Range matches byte offsets
- Checksum verification before concatenation
- Atomic finalization prevents partial writes
- Protection against accidental overwriting

**Note**: Local SHA-256 checksum does not prove authenticity without a trusted expected checksum. Used for recovery and detecting local inconsistencies.

## 7. Persistence Layer

### Database Schema
```sql
CREATE TABLE downloads (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL,
    output_path TEXT NOT NULL,
    total_bytes INTEGER,
    content_type TEXT,
    content_encoding TEXT,
    etag TEXT,
    last_modified TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    status TEXT NOT NULL,
    error TEXT
);

CREATE TABLE chunks (
    id INTEGER PRIMARY KEY,
    download_id INTEGER NOT NULL,
    start_byte INTEGER NOT NULL,
    end_byte INTEGER NOT NULL,
    downloaded_bytes INTEGER NOT NULL DEFAULT 0,
    temporary_path TEXT,
    status TEXT NOT NULL,
    error TEXT,
    retries INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (download_id) REFERENCES downloads(id)
);
```

### Recovery Procedure
1. Load all downloads with status != COMPLETED, FAILED, CANCELLED
2. For each download:
   - Re-validate HTTP metadata (ETag/Last-Modified)
   - Check existing chunks
   - Requeue incomplete chunks
3. Resume from most recent consistent state

## 8. Progress System

### Progress Events
```python
@dataclass
class ProgressEvent:
    download_id: int
    chunk_id: int | None
    bytes_transferred: int
    speed: float          # bytes/sec
    status: str
    error: str | None
    timestamp: int
```

### Aggregation Logic
- Calculate per-chunk progress: `(downloaded_bytes / chunk_size) * 100`
- Calculate file progress: `(sum(downloaded_bytes) / total_bytes) * 100`
- Calculate ETA: `remaining_bytes / average_speed`
- Emit events via async queue for non-blocking updates

## 9. Module Structure

```
src/forgedl/
├── __init__.py
├── cli.py              # CLI interface (Typer)
├── models.py           # Domain models
├── transport.py        # HTTP transport layer
├── scheduler.py        # Chunk scheduling
├── writer.py           # File writing logic
├── verifier.py         # Checksum verification
├── persistence.py      # SQLite operations
├── progress.py         # Progress tracking
└── engine.py           # Core download engine
```

## 10. Testing Architecture

### Test Infrastructure
- Local aiohttp web servers
- Controlled failure injection
- Checksum verification
- Concurrent write testing

### Key Test Cases
1. **Parallel Downloads**: Verify multiple chunks download concurrently
2. **Out-of-Order Completion**: Test chunks finishing in random order
3. **Server Limitations**: Simulate servers that ignore Range headers
4. **Partial Failures**: Verify retry logic and chunk recovery
5. **Concurrency Limits**: Ensure global HTTP request limits
6. **Data Integrity**: Verify checksums match expected values
7. **Recovery**: Test resume after process restart

## 11. Implementation Plan

**Phase 2: Domain models and configuration**
- Deliverables: models.py with Download/Chunk classes
- Completion: All model tests pass

**Phase 3: HTTP transport and capability detection**
- Deliverables: transport.py with HEAD/GET logic
- Completion: HTTP tests pass

**Phase 4: Parallel chunk engine and file writing**
- Deliverables: engine.py, writer.py
- Completion: Parallel download tests pass

**Phase 5: Persistence, resume and crash recovery**
- Deliverables: persistence.py
- Completion: Recovery tests pass

**Phase 6: Progress/event system**
- Deliverables: progress.py
- Completion: Progress tracking tests pass

**Phase 7: CLI/TUI integration**
- Deliverables: cli.py updates
- Completion: CLI tests pass

**Phase 8: Integration testing, hardening, performance and documentation**
- Deliverables: Full test suite, docs
- Completion: All tests pass

## 12. Migration Path

- Preserve existing CLI interface
- Maintain database schema compatibility
- Provide clear upgrade instructions
- Ensure backward compatibility with existing download records

## 13. Technical Decisions

### 1. HTTP Ranges
- Use a real Range bytes=0-0 probe to detect server support for range requests.
- Validate the response with exact 206/Content-Range headers.
- Implement a safe fallback to sequential download when the server returns 200.
- Cancel outstanding range workers before falling back to sequential mode to avoid resource waste.

### 2. Content Encoding
- Ensure consistent byte representation for all ranges by normalizing content encoding.
- Use identity encoding as the default and validate responses.
- Leverage aiohttp's automatic decompression for gzip and deflate encodings.
- Validate that the Content-Encoding header matches the expected encoding and handle mismatches gracefully.

### 3. File Integrity
- Specify expected chunk lengths and validate them during download.
- Use unique temporary files for each chunk to ensure isolation.
- Flush and fsync each chunk after writing to ensure durability.
- Verify checksums (SHA-256) for each chunk before concatenation.
- Assemble chunks in order and finalize the staging file atomically.
- Protect existing destination files by verifying they are not corrupted before overwriting.

### 4. Crash Consistency
- Write chunks to temporary files first, then sync them to disk before updating the database.
- Verify each chunk's checksum before updating its status in the database.
- Commit the chunk state to SQLite only after successful verification and disk sync.
- In case of inconsistencies, recover by re-validating HTTP metadata and requeuing incomplete chunks.

### 5. Database
- Implement schema versioning to handle database migrations.
- Use foreign keys with uniqueness constraints to maintain referential integrity.
- Enforce transactions for all database operations to ensure atomicity.
- Validate the database schema on startup and migrate if necessary.

### 6. State Transitions
- Define explicit valid transitions for downloads and chunks:
  - Downloads: PENDING → DOWNLOADING → (COMPLETED|FAILED|PAUSED|CANCELLED)
  - Chunks: PENDING → DOWNLOADING → (COMPLETED|FAILED|CANCELLED|VERIFYING|VERIFIED)
- Allow retries for failed chunks up to a maximum limit.
- Support pause and resume functionality for downloads.
- Ensure cancellation propagates to all associated chunks.

### 7. Progress
- Use snapshot semantics for progress events to avoid race conditions.
- Sample speed over a sliding window to smooth outliers.
- Account for retries by resetting the speed calculation when a chunk is retried.
- Avoid double-counting bytes by tracking downloaded bytes per chunk accurately.

### 8. Concurrency
- Clarify global request limits (default: 8 concurrent HTTP requests) vs per-file chunk limits (default: 4 concurrent chunks).
- Use semaphores to enforce these limits and ensure task scheduling is bounded.
- Prioritize chunk scheduling based on download progress and chunk size.

## 14. Repository Inventory

The repository includes the following key files:

- `tests/test_utils.py`: Contains utility functions for testing.
- Intentional RAR test files: Used for testing specific file formats and edge cases.
