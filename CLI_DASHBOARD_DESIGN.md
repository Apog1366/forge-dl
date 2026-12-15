# CLI Dashboard Design

## Overview

Forge-DL's CLI dashboard is a Rich-based terminal interface that provides real-time visibility into downloads, their chunks, concurrent execution status, and the background service state.

## Architecture

```
┌─────────────────┐     IPC Events     ┌──────────────────┐
│  CLI Dashboard  │◄───────────────────┤  Background      │
│  (Rich Live)    │                    │  Service         │
└────────┬────────┘                    └────────┬─────────┘
         │                                        │
         │ IPC Connection                         │
         │                                        │
         ▼                                        ▼
┌─────────────────┐                    ┌──────────────────┐
│  IPC Client     │                    │  Download Engine │
│  (dashboard.py) │                    │  + Scheduler     │
└─────────────────┘                    └──────────────────┘
         │                                        │
         │ Database                               │ Database
         ▼                                        ▼
┌─────────────────────────────────────────────────────────┐
│                    SQLite Database                      │
│  downloads.db - Persistent download state              │
└─────────────────────────────────────────────────────────┘
```

## Components

### IPCClient (`dashboard.py`)

A lightweight IPC client that:
- Connects to the service via Unix domain socket
- Sends requests and receives responses
- Reads streaming events for real-time updates
- Handles connection errors gracefully

### Dashboard (`dashboard.py`)

The main dashboard class that:
- Manages download state dictionary
- Handles IPC communication
- Renders the terminal interface using Rich Live
- Provides keyboard input handling
- Calculates speeds and ETAs

### Data Structures

#### ChunkInfo
Represents a single chunk's state:
- `id`: Chunk identifier
- `start_byte`, `end_byte`: Byte range
- `downloaded_bytes`: Current progress
- `status`: pending, downloading, completed, paused, failed, etc.
- `retries`: Number of retry attempts

#### DownloadInfo
Represents a download's state:
- `id`: Download identifier
- `url`: Source URL
- `output_path`: Destination file
- `status`: Current status
- `downloaded_bytes`, `total_bytes`: Size information
- `progress`: Completion percentage
- `speed_bytes_per_sec`: Current transfer rate
- `chunks`: List of ChunkInfo objects

## Telemetry Flow

1. **Service Side** (`service/download_handler.py`):
   - Progress callbacks from `DownloadManager`
   - Events enqueued to broadcast queue
   - IPC server broadcasts events to clients

2. **IPC Protocol** (`service/ipc.py`):
   - Frame-based protocol with header + payload
   - Three message types: REQUEST, RESPONSE, EVENT
   - Events include: DOWNLOAD_PROGRESS, DOWNLOAD_COMPLETE, CHUNK_PROGRESS, etc.

3. **Client Side** (`dashboard.py`):
   - Connects to service, reads INITIAL_SYNC
   - Processes events to update local state
   - Renders updates via Rich Live

## Speed and ETA Calculation

### Speed Calculation
- Uses monotonic time for rate calculations
- Per-download speed from last reported bytes over time
- Global speed = sum of active download speeds

### ETA Calculation
- ETA = remaining_bytes / speed_bytes_per_sec
- When speed is 0 or unknown: ETA = "Unknown"
- When remaining_bytes is 0: ETA = "Complete"

### Smoothing
- Uses latest reported speed values
- No moving average to avoid oscillation

## Keyboard Controls

| Key | Action |
|-----|--------|
| D | Add download (prompts for URL) |
| P | Pause selected download |
| R | Resume selected download |
| C | Cancel selected download |
| V | Verify download |
| I | Show info |
| J/K | Navigate up/down |
| Enter | Show chunk details |
| Q | Exit dashboard |

## Display Sections

### 1. Header
Shows:
- Application title
- Service status (running/stopped)
- Active download count
- Global throughput

### 2. Downloads Table
Columns:
- ID
- Status (color-coded)
- Filename
- Progress (text)
- Bytes downloaded/total
- Current speed
- ETA

### 3. Footer
Keyboard controls reference

## Service Management

The dashboard automatically:
1. Checks if the service is running
2. Starts the service if not running
3. Handles service disconnection gracefully
4. Does NOT stop the service on exit

Commands for manual service control:
- `forgedl service status` - Check status
- `forgedl service start` - Start service
- `forgedl service stop` - Stop gracefully
- `forgedl service restart` - Restart