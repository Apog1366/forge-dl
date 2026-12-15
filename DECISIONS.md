# Forge-DL Technical Decisions

## Milestone 2: TUI State Management and Formatting

### 1. State Store Architecture
- **Decision**: Implement a centralized state store in `tui/state.py` separate from IPC transport
- **Rationale**: Separation of concerns - transport handles wire protocol, state store handles client-side caching
- **Implementation**: `TUIStateStore` class with event-driven updates

### 2. Event Sequencing for Staleness Detection
- **Decision**: Use the service-provided sequence number to detect and ignore stale events
- **Rationale**: The service tags each lifecycle event with a monotonic sequence; clients can use this to prevent showing obsolete state
- **Implementation**: Store `_observed_seq` and compare against event `seq` field

### 3. Formatting Helpers as Pure Functions
- **Decision**: Implement all formatting as pure functions without Textual dependencies
- **Rationale**: Separation of concerns - display logic should be independent of widget framework
- **Implementation**: Functions in `tui/formatters.py` that take values and return strings

### 4. INITIAL_SYNC on Connect
- **Decision**: The state store accepts INITIAL_SYNC to establish baseline state
- **Rationale**: Allows TUI clients to reconstruct state after disconnect/reconnect
- **Implementation**: `apply_initial_sync()` method replaces entire download dictionary

### 5. Progress Event Handling
- **Decision**: Progress events can create new downloads if they don't exist
- **Rationale**: Edge case where progress events arrive before INITIAL_SYNC due to timing
- **Implementation**: `_handle_progress_event` creates missing entries with available data

### 6. Download-Level Progress Cadence (Latency Fix)
- **Decision**: Rate-limit `update_download(...)` calls to a fixed interval
  (`DOWNLOAD_PROGRESS_INTERVAL = 0.2s`) inside the chunk-streaming loop.
- **Rationale**: The aggregate update is now emitted during the transfer
  (it used to fire only once, after every chunk finished), which caused
  multi-second freezes in the CLI/TUI progress bar. A bounded cadence gives a
  responsive display (~4-5 updates/sec) without flooding the queue or
  hammering the event loop on every 64 KiB write.
- **Implementation**: `self._progress_tracker.update_download(...)` is called
  only when `monotonic() - last_download_report >= interval`; chunk-level
  `update_chunk(...)` is still reported every write for fine-grained detail.

### 7. Stream Download Progress Throttling (Fix)
- **Decision**: Apply the same `DOWNLOAD_PROGRESS_INTERVAL = 0.2s` throttling
  to `_download_with_session()` that was already applied to `_download_chunk_attempt()`.
- **Rationale**: Previously, `_download_with_session()` reported progress on EVERY
  64KB chunk write without throttling, causing rapid-fire events that overwhelmed
  the IPC layer and caused the progress bar animation to appear frozen or stale.
  Throttling limits events to ~4-5 per second, giving smooth, responsive updates.
- **Implementation**: Added `last_download_report` tracking and throttling check
  before calling `progress_tracker.update_download()` in the main streaming loop.

### 8. Bulk CLI Operations for Retry, Resume, Verify, Pause

- **Decision**: Implement `retry --all`, `resume --all`, `verify --all`, and `pause --all` as IPC-based bulk operations
- **Rationale**: Users need to effectively manage multiple downloads without manually specifying each ID
- **Implementation**:
  - Added `BULK_RETRY_DOWNLOADS`, `BULK_RESUME_DOWNLOADS`, `BULK_VERIFY_DOWNLOADS`, `BULK_PAUSE_DOWNLOADS` IPC methods
  - Each bulk operation:
    - Selects eligible downloads through the service
    - Preserves original URL and destination configuration
    - Respects existing concurrency and validation rules
    - Reports per-download and aggregate results
    - Supports `--all` flag with `--yes` for scripting
  - CLI commands use IPC to communicate with the service; no direct database access

## Milestone 3: Download List Screen

### 1. Separation of Display from State
- **Decision**: Screen widget receives state updates from state store but doesn't own state
- **Rationale**: Keeps display layer independent and testable; state store remains the single source of truth
- **Implementation**: Screen passes events to state store for processing, then queries state for display

### 2. Connection Status Indicator
- **Decision**: Use a visual indicator (●/○) to show connection status vs service
- **Rationale**: Simple, clear visual feedback that works in narrow terminals; green/red coloring
- **Implementation**: Static widget with CSS classes that update on connection state changes

### 3. Keyboard Navigation
- **Decision**: Support arrow keys for row navigation, Q to quit
- **Rationale**: Standard TUI conventions; minimal key binding reduces confusion
- **Implementation**: Bindings on screen; DataTable handles cursor movement

### 4. Screen Inheritance from Textial Screen (not Widget)
- **Decision**: All TUI screen classes inherit from `textual.screen.Screen` instead of `Widget` (Static)
- **Rationale**: Textual's `App.push_screen()` requires a `Screen` instance or registered screen name; `Widget` subclasses like `Static` cannot be used directly
- **Implementation**: Import `Screen` from `textual.screen`; all screen classes (`DownloadListScreen`, `HelpScreen`, `DetailScreen`, `SettingsScreen`, `AddDownloadDialog`, `StopServiceConfirmScreen`) inherit from `Screen`
- **Location**: `src/forgedl/tui/screen.py` class definitions

### 4. Event-Driven UI Updates
- **Decision**: Screen refreshes automatically on IPC events, never polls
- **Rationale**: Reactive design matches Textual's event model; efficient for live updates
- **Implementation**: IPC client callback processes events through state store, then calls `call_after_refresh()`

### 5. Graceful Disconnection Handling
- **Decision**: Show "Disconnected" message when connection fails
- **Rationale**: User needs clear indication when live updates aren't working
- **Implementation**: Message posted to screen when TUIIPCClient fails to connect

## E.2: IPC Reliability Implementation

### 1. Event Broadcasting Architecture
- **Decision**: Use asyncio.Queue + broadcast task for event broadcasting
- **Rationale**: Avoid blocking sync callbacks in download threads
- **Implementation**: DownloadService._broadcast_events() consumes queue

### 2. Bounded Event Queue
- **Decision**: Fixed size queue with 500 events max (EVENT_QUEUE_MAX_SIZE)
- **Rationale**: Prevents unbounded memory growth under high load
- **Overflow Policy**: progress events dropped via get_nowait()
- **Location**: download_handler.py

### 3. Slow Client Isolation
- **Decision**: Use WRITE_TIMEOUT (5.0s) with independent drain() per client
- **Rationale**: One slow client must not block broadcast to others
- **Implementation**: Each client drainage is independent with timeout
- **Location**: ipc.py broadcast_event() method

### 4. Client Disconnect Handling
- **Decision**: Independent try/except per client in broadcast loop
- **Rationale**: One client failure should not interrupt delivery to others
- **Implementation**: catch Exception around each client iteration
- **Location**: ipc.py broadcast_event() method

### 5. IPC State Provider Integration
- **Decision**: Connect DownloadService.get_snapshot() to IPCServer.set_state_provider()
- **Rationale**: Enable INITIAL_SYNC for client reconnection
- **Implementation**: Called in __main__.py run_service() before server starts
- **Location**: __main__.py line 83, ipc.py set_state_provider()

### 6. Initial Sync (INITIAL_SYNC) Event
- **Decision**: Send INITIAL_SYNC event on each new client connection
- **Rationale**: Allow clients to reconstruct state after disconnect
- **Implementation**: IPCServer._handle_client() sends snapshot with async drain
- **Location**: ipc.py _handle_client() method

### 7. Lifecycle Event Queue
- **Decision**: Separate bounded queue for COMPLETE, ERROR, PAUSED events
- **Rationale**: Lifecycle events must not be lost due to progress saturation
- **Implementation**: LIFECYCLE_QUEUE_MAX_SIZE = 10, priority in broadcast loop
- **Location**: download_handler.py

### 8. Lifecycle Event Priority
- **Decision**: Broadcast loop checks lifecycle queue first
- **Rationale**: Critical events get priority over progress events
- **Implementation**: Non-blocking check with timeout for progress queue
- **Location**: download_handler.py _broadcast_events() method

### 9. Lifecycle Event Delivery Reliability
- **Decision**: Best-effort async put with retry for lifecycle events
- **Rationale**: COMPLETE, ERROR, PAUSED must never be silently dropped
- **Implementation**: `_record_lifecycle()` persists the status to the database first, then `_notify_lifecycle()` tries a blocking put (5s timeout) onto the bounded lifecycle queue
- **On saturation**: if the queue is full, the service does not stall the download thread; it reconciles already-connected clients via a fresh INITIAL_SYNC instead
- **Location**: download_handler.py `_record_lifecycle()`, `_notify_lifecycle()`; `LIFECYCLE_PUT_TIMEOUT = 5.0`

### 10. PAUSED Event Emission
- **Decision**: Implement _enqueue_pause() for DOWNLOAD_PAUSED events
- **Rationale**: PAUSED is a lifecycle event that must be delivered
- **Implementation**: Updates DB status, queues event at lifecycle priority
- **Location**: download_handler.py _enqueue_pause() method

### 11. Reconciliation Event Log (bounded)
- **Decision**: Record lifecycle events in a bounded `OrderedDict` (`_event_log`, `MAX_EVENT_LOG_SIZE = 1000`), evicting oldest entries first
- **Rationale**: Provide the authoritative `dirty_downloads` view for snapshot diffing without an unbounded in-memory structure
- **Implementation**: Appended in `_record_lifecycle` under the shared DB lock; exposed via snapshot `dirty_downloads`
- **Location**: download_handler.py

### 12. Monotonic Event Sequencing and Per-Client Versioning
- **Decision**: Tag every broadcast/INITIAL_SYNC event with a monotonic `seq`; track per-writer observed versions
- **Rationale**: Let the service skip stale or repeated events so a client can never be pushed back to obsolete state
- **Implementation**: `IPCServer._event_seq`, `_writer_versions`, and stale-skip in `broadcast_event()`; `encode_event(..., seq=)`
- **Location**: ipc.py `encode_event()`, `broadcast_event()`, `_next_event_seq()`

### 13. Automatic Reconciliation for Already-Connected Clients
- **Decision**: When a lifecycle event cannot enter the bounded queue, push a fresh INITIAL_SYNC to connected clients instead of dropping the transition
- **Rationale**: Already-connected clients that missed a transition must reconcile without a reconnect or manual GET_DOWNLOAD
- **Implementation**: `_notify_lifecycle` schedules `reconcile_connected_clients([download_id])`, which bumps the client's observed version and sends a fresh INITIAL_SYNC carrying the authoritative DB snapshot
- **Location**: download_handler.py `_notify_lifecycle()`, ipc.py `reconcile_connected_clients()`

### 14. Bounded Lock Retry (no select())
- **Decision**: Implement database lock waits as a bounded non-blocking retry loop, not `select()` + blocking `flock()`
- **Rationale**: On Linux a `flock`-guarded fd does not generate pollable wakeup events, so `select()` can report "ready" while the lock is still held, then a blocking `flock` hangs forever
- **Implementation**: `flock(LOCK_NB)` polling on a `time.monotonic()` deadline with a ~20 ms interval; returns `False` on timeout
- **Location**: lifecycle.py `acquire_database_shared_lock()`, `acquire_database_exclusive_lock()`, `wait_for_database_lock()`

## Phase B: Database Coordination

### 11. Database Shared/Exclusive Lock
- **Decision**: Implement database lock file separate from singleton lock
- **Rationale**: Phase B requires explicit shared/exclusive coordination
- **Implementation**: ServiceLifecycle manages forgedl-db.lock with flock
- **Location**: lifecycle.py acquire_database_shared_lock(), acquire_database_exclusive_lock()

### 12. CLI Flush Coordination
- **Decision**: CLI flush command with exclusive lock
- **Rationale**: Destructive operations need exclusive access
- **Implementation**: flush_downloads() acquires exclusive lock before deletion
- **Location**: cli.py flush_downloads() command

### 13. SQLite WAL Mode
- **Decision**: Use SQLite WAL (Write-Ahead Logging) for concurrency
- **Rationale**: Native SQLite concurrency support
- **Location**: database.py connect() line 30
- **Note**: WAL provides basic concurrency, flock provides application-level coordination

### 14. Single Canonical Database Location
- **Decision**: The service resolves the database with `cli.get_database_path()`, exactly like the CLI, rather than deriving it from the service runtime dir
- **Rationale**: The service and CLI must access one database, otherwise a restart makes previously created records invisible. A prior fix that pointed the service at `<runtime_dir>/downloads.db` to isolate tests broke this invariant and caused records to disappear after `forgedl service restart`
- **Implementation**: `DownloadService.initialize()` uses `cli.get_database_path()`; tests isolate the canonical path instead of the service path
- **Location**: `src/forgedl/service/download_handler.py` `DownloadService.initialize()`; `tests/conftest.py` autouse isolation fixture

### 14. ConcurrencyLimiter Implementation
- **Decision**: Use custom ConcurrencyLimiter class instead of asyncio.Semaphore
- **Rationale**: Need runtime-adjustable limit via set_limit() method; asyncio.Semaphore cannot change limit after creation
- **Implementation**: Thread-safe using threading.Lock; waiters use per-waiter asyncio.Event; wake waiters via loop.call_soon_threadsafe()
- **Properties**: exactly-once release guarantee via `if self._active > 0` check in release(); the active counter is a shared count, not individual permit ownership tracking
- **Location**: downloader.py ConcurrencyLimiter class

### 15. Test Timeout Fix (Python 3.14)
- **Decision**: Use asyncio.wait_for() wrapper instead of asyncio.gather(..., timeout=...)
- **Rationale**: `asyncio.gather()` does not have a timeout parameter - this is not a Python version issue but incorrect API usage. The correct pattern is `asyncio.wait_for(asyncio.gather(*tasks), timeout=X)`
- **Implementation**: Replace `asyncio.gather(task1, task2, timeout=5.0)` with `asyncio.wait_for(asyncio.gather(task1, task2), timeout=5.0)`
- **Note**: The previous report incorrectly called this a Python 3.14 regression; it is incorrect API usage that has always failed

## CLI Flush Command

### 14. Flush Command Implementation
- **Decision**: Implement `forgedl flush` command
- **Rationale**: Provide database cleanup capability
- **Options**: --completed (filter), --yes (skip confirmation)
- **Safety**: Cannot delete active downloads, acquires exclusive lock
- **Location**: cli.py flush_downloads()

## Phase A: TUI / Async IPC Client

### 1. Optional `tui` Extra for Textual
- **Decision**: Ship the TUI framework (Textual) behind an optional dependency group, not as a hard dependency, and keep the transport layer free of any Textual import.
- **Rationale**: The background service and CLI must remain installable and fully testable without the UI toolkit; Textual pulls a large widget tree that most users never need. The transport client in `src/forgedl/tui/client.py` uses only the standard library (`asyncio`, `json`, `struct`) and the service's `IPCProtocol`.
- **Implementation**: `pyproject.toml` `[project.optional-dependencies]` adds `tui = ["textual>=0.90"]`; transport modules never import `textual`; the application/presentation layer is the only place that may import Textual.
- **Location**: `pyproject.toml`, `src/forgedl/tui/`.

### 2. Launch Contract
- **Decision**: `forgedl` with no arguments opens the TUI; exiting the TUI does **not** shut down the background service.
- **Rationale**: The service is a long-lived daemon clients connect to. A client process terminating (including the user closing the TUI) must leave the service running so other clients stay connected and no in-flight download is lost.
- **Implementation**: The transport client's `aclose()` only tears down the client's own socket; it never signals the service to stop.

### 4. TUI Button Handlers and Interactive Controls
- **Decision**: Implement button handlers for all visible TUI controls and connect them to IPC operations
- **Rationale**: Users expect visible buttons to work; unconnected handlers lead to dead-end UI
- **Implementation**:
  - Add `on_button_pressed` handler to `DownloadListScreen` for main action buttons
  - Add `on_button_pressed` handler to `AddDownloadDialog` for dialog actions
  - Use `self.notify()` for feedback instead of console printing
  - Implement download operations (pause, resume, cancel, retry, add) via IPC
- **Location**: `src/forgedl/tui/screen.py`

### 5. TUI Shutdown Flow Implementation
- **Decision**: Implement complete Stop Service flow with download pausing and service termination verification
- **Rationale**: Users need a reliable way to shutdown the service; the confirmation dialog alone was insufficient
- **Implementation**:
  - `_do_shutdown` method pauses active downloads
  - Sends SHUTDOWN IPC request to the service
  - Verifies service termination via lifecycle check
  - Uses `lifecycle.stop_service()` and `lifecycle.is_service_running()` for verification
- **Location**: `ForgeDLApp` in `src/forgedl/tui/screen.py`

### 6. TUI Quit vs Stop Service Separation
- **Decision**: Keep Quit (Q) and Stop Service (Shift+Q) as separate operations
- **Rationale**: These have different user expectations and consequences
- **Implementation**:
  - `action_quit()` exits the TUI only via `self.app.exit()`
  - `action_stop_service()` shows confirmation dialog, then calls `_do_shutdown()` for full service shutdown
- **Location**: Key bindings and action methods in `screen.py`

## Phase 4: TUI Fixes and Bug Corrections

### 7. DataTable Row Selection API Fix
- **Decision**: Use `_row_locations.get_key()` to get row key from cursor position
- **Rationale**: Textual DataTable in version 8.2.8 does not have a public `get_key()` method. The row keys are stored in an internal TwoWayDict (`_row_locations`) which maps RowKey objects to row indices. To get the key for a row index, we must use `table._row_locations.get_key(row_idx)` which returns a `RowKey` object. The `RowKey` is a `StringKey` with a `.value` attribute containing the string key.
- **Implementation**:
  - Modified `_get_selected_download_id()` in `DownloadListScreen` to use `table._row_locations.get_key(row_idx)`
  - Added proper edge case handling:
    - Empty table (row_count == 0)
    - Invalid cursor position (negative or out of range)
    - Missing row keys
    - Malformed download IDs
  - Display user notification when selection is invalid
- **Location**: `src/forgedl/tui/screen.py` `_get_selected_download_id()` method

### 8. Stored Download Screen Reference for Shutdown
- **Decision**: Store a reference to the DownloadListScreen in ForgeDLApp for shutdown flow
- **Rationale**: When the Stop Service confirmation dialog is shown, `self.screen` becomes the dialog, not the download list screen. The shutdown flow originally tried to access the IPC client from `self.screen`, which failed because the screen had changed.
- **Implementation**:
  - Added `_download_screen` attribute to `ForgeDLApp`
  - Set this reference in `on_mount()` after pushing the download screen
  - Modified `action_stop_service()` to use `self._download_screen` instead of `self.screen`
  - Modified `_do_shutdown()` to use `self._download_screen._client` and `self._download_screen._connected`
  - Modified `_pause_active_downloads()` to use stored reference
- **Location**: `src/forgedl/tui/screen.py` ForgeDLApp class

### 9. TUI Action Handlers Use Selection Helper
- **Decision**: All selection-dependent actions use the corrected `_get_selected_download_id()` helper
- **Rationale**: Avoids code duplication and ensures consistent handling of invalid selections
- **Actions using the helper**: Pause, Resume, Cancel, Retry, Details
- **Implementation**: Each action calls `_get_selected_download_id()` and only proceeds if a valid ID is returned
- **Location**: `src/forgedl/tui/screen.py` action methods in `DownloadListScreen`

### 3. Single-Reader, Correlated-Request Transport
- **Decision**: One connection owns exactly one reader task, a `dict[str, Future]` pending map keyed by request `id`, a write lock, and request-id correlation via the service-defined `id`.
- **Rationale**: Shared-memory asyncio guarantees a single event loop thread, so one reader task avoids frame races; correlating by `id` is the protocol's native mechanism and makes out-of-order responses correct.
- **Location**: `src/forgedl/tui/client.py`.

## Licensing

### 15. Apache License 2.0
- **Decision**: License project under Apache License, Version 2.0
- **Copyright**: 2026 APO G
- **Contact**: mhg1366@gmail.com
- **Files**: LICENSE, NOTICE, CONTRIBUTING.md created