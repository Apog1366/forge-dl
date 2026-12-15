# Forge-DL Known Issues

## E.2 Reliability Issues

### 1. Lifecycle Event Queue Saturation
- **Status**: MITIGATED
- **Details**: Lifecycle events (COMPLETE, ERROR, PAUSED) use blocking put with 5s timeout
- **Impact**: Events may wait if broadcast is slow, but never dropped
- **Mitigation**: State changes recorded in database - clients can reconcile via INITIAL_SYNC or GET_DOWNLOAD

### 2. INITIAL_SYNC Consistency
- **Status**: DOCUMENTED LIMITATION
- **Details**: Snapshot generation reads from database synchronously
- **Impact**: Very large databases could cause connection delays
- **Mitigation**: Drain timeout prevents indefinite blocking

### 3. Client-Side Event Catch-Up
- **Status**: IMPLEMENTED FOR CONNECTED CLIENTS / LIMITED FOR DISCONNECTED
- **Details**: Already-connected clients that miss a transition auto-reconcile: when a lifecycle event cannot enter the bounded queue, `_notify_lifecycle` schedules `reconcile_connected_clients()`, which bumps the client's observed version and sends a fresh INITIAL_SYNC carrying the authoritative database snapshot. Also, `broadcast_event()` skips any event whose `seq` is `<=` the client's observed version, so a client can never be shown stale state.
- **Impact**: Unconnected clients still cannot replay missed events while offline. They must reconstruct state via GET_DOWNLOAD or LIST_DOWNLOADS after reconnecting (and rely on the on-connect INITIAL_SYNC).
- **Mitigation**: Database is authoritative; reconcile is driven from the database state, not from a replay buffer.

### 4. Event Ordering Race
- **Status**: MITIGATED
- **Details**: INITIAL_SYNC sent before broadcast loop starts
- **Impact**: Clients receive snapshot before events if timing is correct
- **Mitigation**: Clock-based sequence IDs could be added for verification

## E.1 Service Infrastructure

### 5. Event Queue Overflow
- **Status**: DOCUMENTED LIMITATION
- **Details**: Progress events can be dropped when EVENT_QUEUE_MAX_SIZE (500) is full
- **Impact**: Missing intermediate progress updates
- **Mitigation**: Progress events are coalesced; lifecycle events have separate queue

### 6. asyncio.gather() Timeout Usage (Python 3.14)
- **Status**: RESOLVED
- **Details**: `asyncio.gather()` never had a `timeout` keyword argument - tests using `asyncio.gather(..., timeout=X)` would fail with TypeError on all Python versions
- **Impact**: Tests using this pattern would fail
- **Resolution**: Use `asyncio.wait_for(asyncio.gather(...), timeout=X)` wrapper instead

### 7. ConcurrencyLimiter Double-Release Behavior
- **Status**: DOCUMENTED
- **Details**: The ConcurrencyLimiter's `release()` method is idempotent - calling it multiple times is safe and will not cause errors (the counter won't go negative)
- **Impact**: No impact - this is intentional safety behavior
- **Note**: Tasks should still release exactly once for correct counting

### 8. Download Progress Throttling (FIXED)
- **Status**: FIXED
- **Details**: The `_download_with_session()` method was reporting progress on every 64KB chunk write without throttling, causing rapid-fire events that could overwhelm the IPC queue and cause clients to see stale progress
- **Impact**: Progress events could flood the queue (potentially 100+ events for a 6MB download)
- **Fix**: Added `DOWNLOAD_PROGRESS_INTERVAL = 0.2s` throttling to `_download_with_session()`, limiting progress events to ~4-5 per second. The same throttling was already implemented in `_download_chunk_attempt()`.

## Phase E.2 Implementation Notes

### Shutdown Recovery
During shutdown, if there are active downloads:
- Pending tasks are cancelled
- Cancelled downloads get PAUSED status
- PAUSED events are queued for IPC delivery
- State is persisted in database

### Cross-Process Coordination
- Multiple processes can share locks for reads
- Only one exclusive lock can exist at a time
- Lock file persists at runtime_dir/forgedl-db.lock
- Stale lock file cleanup is not automatic

## Known Limitations

### 1. No Client-Side Delivery Confirmation
Clients cannot confirm receipt of individual events. They must use state queries for verification.

### 2. No Automatic Event Catch-Up (for disconnected clients)
Already-connected clients auto-reconcile a missed transition via a fresh INITIAL_SYNC (see E.2 issue #3). But a client that is *offline* during an event receives no buffered events; on reconnect it relies on the on-connect INITIAL_SYNC plus the authoritative database state. There is no event replay buffer for offline gaps.

### 3. Synchronous Snapshot Generation
INITIAL_SYNC snapshot generation reads from SQLite. For very large states, could be moved to executor.

### 4. No Lock File Cleanup
Lock files persist after process termination to allow stale detection by new processes. Requires manual cleanup in edge cases.

### 5. WAL Mode Concurrency
SQLite WAL mode provides basic concurrency but heavy write contention may cause issues at scale.

### 6. Records Disappear After Service Restart (FIXED)
- **Status**: FIXED
- **Details**: After `forgedl service restart`, `forgedl info 1` returned "Download ID 1 not found" even though the record existed before the restart.
- **Root Cause**: The service opened its database at `<runtime_dir>/downloads.db` while the CLI used the canonical `cli.get_database_path()` location, so after a restart the service opened an empty database.
- **Fix**: The service now resolves the database via `cli.get_database_path()`, guaranteeing one canonical location for both CLI and service. Records survive restarts.

## CLI Flush Command Issues

### 6. Flush Command TypeError (FIXED)
- **Status**: FIXED
- **Details**: The flush command crashed with `TypeError: unsupported operand type(s) for /: 'str' and 'str'` after successful database deletion
- **Root Cause**: Line 653 attempted `runtime_dir / "chunks"` where `runtime_dir` is a string when `XDG_RUNTIME_DIR` environment variable is set
- **Fix**: Use `lifecycle.runtime_dir` which is always converted to a Path object by the ServiceLifecycle constructor

### 7. Flush Command Missing --all Option
- **Status**: FIXED
- **Details**: No option to delete ALL download records including pending, downloading, paused, and other non-terminal states
- **Fix**: Added `--all` / `-a` option to flush_downloads command

### 8. Flush Command Error Misreporting
- **Status**: FIXED
- **Details**: Post-deletion cleanup errors would cause the command to report failure even when database deletion succeeded
- **Fix**: Restructured error handling to track database deletion success separately and report cleanup errors as warnings

## TUI State Management

### 9. Progress Event Before INITIAL_SYNC
- **Status**: HANDLED
- **Details**: If DOWNLOAD_PROGRESS events arrive before INITIAL_SYNC (due to timing), the state store creates a minimal entry with available data
- **Impact**: State may briefly show a download before full details arrive
- **Mitigation**: The entry is updated when INITIAL_SYNC arrives

### 10. Sequence-Based Staleness Detection
- **Status**: IMPLEMENTED
- **Details**: The state store tracks the highest observed event sequence and ignores events with seq <= observed
- **Impact**: Clients cannot display stale state from missed events
- **Limitation**: Events without sequence numbers are always processed

## TUI Formatting

### 11. Speed/ETA Calculation Requires Previous Value
- **Status**: DOCUMENTED LIMITATION
- **Details**: Format helpers for speed and ETA require both current and previous downloaded bytes
- **Impact**: First progress update shows 0 or N/A for speed
- **Mitigation**: Track previous state in Presentation layer

## TUI Download List Screen

### 12. No Reconnection Logic
- **Status**: TODO - Future Milestone
- **Details**: The screen detects disconnection but does not automatically reconnect
- **Impact**: User must close and restart TUI to reconnect
- **Mitigation**: Leave disconnect state visible; reconnect logic in future milestone

### 13. No Download Selection Details
- **Status**: DOCUMENTED LIMITATION
- **Details**: Screen shows list but no detail view for selected download
- **Impact**: Cannot view chunk details, retry, pause, etc.
- **Mitigation**: Detail screen planned for later milestone

### 14. Terminal Width Handling
- **Status**: DOCUMENTED LIMITATION
- **Details**: Long filenames may wrap or truncate in narrow terminals
- **Impact**: Column alignment may break in very small terminals
- **Mitigation**: Current layout handles typical terminal widths (80+ chars)

## TUI Interactive Controls (Fixed in Milestone 4)

### 16. TUI Button Handlers Not Connected (FIXED)
- **Status**: FIXED
- **Details**: Visible buttons in the TUI (Add, Pause, Resume, Cancel, Retry, Details, Refresh, etc.) did not have event handlers connected
- **Root Cause**: The `DownloadListScreen` class had buttons defined in `compose()` but no `on_button_pressed` handler was implemented to route button clicks to the appropriate actions
- **Fix**: Added `on_button_pressed` method to `DownloadListScreen` that routes button clicks to corresponding action methods

### 17. TUI Download Operations Used Rich Console Output (FIXED)
- **Status**: FIXED
- **Details**: Download operations (pause, resume, cancel, retry, add) used `rich.console.Console.print()` instead of Textual-native feedback
- **Root Cause**: The original implementation used Rich console output for feedback, which interferes with the Textual interface
- **Fix**: Changed all operations to use `self.notify()` for Textual-native notifications that integrate with the TUI

### 18. TUI Stop Service Flow Incomplete (FIXED)
- **Status**: FIXED
- **Details**: The `StopServiceConfirmScreen` called `self.app._do_shutdown()` which did not exist
- **Root Cause**: The shutdown flow was partially implemented with a confirmation dialog but the actual shutdown method was missing
- **Fix**: Implemented `_do_shutdown` method in `ForgeDLApp` that:
  1. Pauses active downloads
  2. Verifies state persistence
  3. Sends SHUTDOWN IPC request to the service
  4. Verifies service termination
  5. Closes the TUI cleanly

### 19. TUI Add Download Dialog Missing Handler (FIXED)
- **Status**: FIXED
- **Details**: The `AddDownloadDialog` had input fields and buttons but no `on_button_pressed` handler
- **Root Cause**: Button handlers were never implemented for the dialog
- **Fix**: Added `on_button_pressed` method and `_add_download` method to handle URL input and download initiation

## TUI Fixes for DataTable Selection and Stop Service (Milestone 4)

### 20. DataTable Row Selection API in Textual 8.2.8
- **Status**: FIXED
- **Details**: `table.get_key(row_idx)` crashed with `AttributeError: 'DataTable' object has no attribute 'get_key'`
- **Root Cause**: Textual 8.2.8's DataTable does not have a public `get_key()` method. Row keys are stored internally in `_row_locations`, a `TwoWayDict` that maps `RowKey` objects to row indices. To retrieve the key for a row index, we must use the internal `_row_locations.get_key()` method.
- **Fix**: Modified `_get_selected_download_id()` to use `table._row_locations.get_key(row_idx)` which returns a `RowKey` object. The `RowKey` is a `StringKey` with a `.value` attribute containing the string key. Added proper edge case handling for empty tables, invalid cursor positions, and missing keys.

### 21. Stop Service Confirmation Dialog Can't Access IPC Client
- **Status**: FIXED
- **Details**: Clicking Stop Service opened the confirmation dialog, but confirming the shutdown did nothing because the IPC client could not be accessed
- **Root Cause**: When the confirmation dialog is shown, `self.screen` becomes the dialog, not the `DownloadListScreen`. The `_do_shutdown()` method tried to get the IPC client from `self.screen`, which failed because the screen had changed.
- **Fix**: Added `_download_screen` attribute to `ForgeDLApp` that stores a reference to the `DownloadListScreen`. Modified `action_stop_service()`, `_do_shutdown()`, and `_pause_active_downloads()` to use the stored reference instead of `self.screen`.

### 22. Selection-Dependent Actions Use Centralized Helper
- **Status**: FIXED
- **Details**: Pause, Resume, Cancel, Retry, and Details actions need the selected download ID
- **Implementation**: All these actions now use the corrected `_get_selected_download_id()` helper, ensuring consistent handling of invalid selections and avoiding code duplication

## TUI Startup Issues (Fixed in Milestone 3)

### 15. TUI Screen TypeError: push_screen Requires Screen (FIXED)
- **Status**: FIXED
- **Details**: Running `forgedl` crashed with `TypeError: push_screen requires a Screen instance or str; not DownloadListScreen()` because screen classes inherited from `Static` (Widget) instead of `Screen`
- **Root Cause**: All screen classes (`DownloadListScreen`, `HelpScreen`, `DetailScreen`, `SettingsScreen`, `AddDownloadDialog`, `StopServiceConfirmScreen`) inherited from `Static` which is a Widget, not a Screen. Textual's `push_screen()` method requires Screen instances.
- **Fix**: Changed all screen classes to inherit from `textual.screen.Screen` instead of `Static`. Also fixed the `install_screen()` method name (was using deprecated `register_screen()`).
- **Impact**: TUI now starts correctly and displays the download list screen
### 23. Bulk CLI Operations for Retry, Resume, Verify, Pause
- **Status**: IMPLEMENTED
- **Details**: No existing issues, but implemented for completeness and user productivity
- **Implementation**: Added `--all` flag to retry, resume, verify, and pause commands with IPC-based bulk operations
- **Features**:
  - Service-side bulk handlers for each operation type
  - Eligibility checking (state, URL, file existence)
  - Per-download result reporting
  - Aggregate summary counts
  - Confirmation prompts (skippable with `--yes`)
  
Summary of Bugs and Reliability Issues
Bug #1: Duplicate Import (Fixed ✅)
- File: src/forgedl/downloader.py, line 23-24
- Problem: from .database import DownloadDatabase was imported twice
- Fix Applied: Removed the duplicate import
Issue #2: Speed Calculation Test Failure (Pre-existing)
- File: tests/test_progress.py::TestProgressTracker::test_speed_calculation
- Problem: The test expects speed_bytes_per_sec == 200.0 but the SpeedCalculator uses exponential moving average (EMA) with alpha=0.3
- Analysis: With EMA smoothing, the speed calculation becomes smoothed = 0.3 * instant + 0.7 * previous. When time is mocked in the test, the first reading at t=0 returns 0 speed, and subsequent readings are smoothed, resulting in 100.0 instead of the expected 200.0
- Status: Documented as pre-existing in HOME_INVESTIGATION/PHASE1_DIAGNOSIS.md
Issue #3: Semaphore vs ConcurrencyLimiter Mismatch
- File: Architecture specification vs implementation
- Problem: ARCHITECTURE.md specifies a custom ConcurrencyLimiter class with runtime-adjustable limits via set_limit(), but the implementation uses asyncio.Semaphore which cannot adjust limits at runtime
- Impact: If max_http_requests needs to be changed during runtime, the current implementation would need to create a new semaphore
Issue #4: Event Queue Saturation
- File: src/forgedl/service/download_handler.py, line 57
- Problem: EVENT_QUEUE_MAX_SIZE = 500 could cause progress events to be dropped under high load
- Mitigation: Events are coalesced (oldest event dropped if queue is full)
Issue #5: No Reconnection Logic
- File: src/forgedl/cli.py - WatchProgressHandler
- Problem: The watch progress handler does not implement automatic reconnection when the IPC socket disconnects
- Impact: Users would need to restart the watch command if the connection drops
Issue #6: Redundant temp_dir Assignment
- File: src/forgedl/downloader.py, line 740
- Problem: In _download_parallel_with_session(), temp_dir is assigned twice in some code paths (lines 726 and 740)
- Impact: Minor - adds unnecessary computation but doesn't cause incorrect behavior
Issue #7: Content-Range Validation Edge Case
- File: src/forgedl/downloader.py, _download_chunk_attempt
- Problem: The validation at line 1496 checks if range_end >= total but should also validate range_total != "*" for chunk requests
Test Infrastructure Issue
- Memory Limit: The test suite can OOM (~48%) during full runs due to memory constraints
- Recommendation: Run tests in smaller module groups
Would you like me to investigate any specific issue in more detail or fix any of these issues?
