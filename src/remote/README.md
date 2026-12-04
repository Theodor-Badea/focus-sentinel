
# Focus-Sentinel: Remote Study Rooms

Turn anti-distraction monitoring into a multiplayer accountability session. **Remote Study Rooms** let you and your friends join a shared room over WebSockets, synchronize Pomodoro timer settings, and immediately alert everyone in the room if someone gets caught using their phone.

---

## Core Goals

* **Peer Accountability:** Use real-time social pressure to stay off your phone during focus blocks.
* **Instant Shame Alerts:** Broadcast a live alert to everyone in the room the moment local phone detection triggers.
* **Lightweight Networking:** Keep communication simple and low-overhead using asynchronous WebSockets (`websockets` + `asyncio`) carrying JSON messages.

---

## System Architecture

The remote study module uses a **Client-Relay Server** architecture:

```
 [ Client: User A ] ──┐
                      ├── WebSocket (JSON) ──> [ Relay Server (server.py) ]
 [ Client: User B ] ──┘                             └── Cloudflare Tunnel (wss://)
```

1. **Relay Server (`src/remote/server.py`):** Manages active rooms in memory (`ROOMS`), generates 4-character room codes, syncs timer settings, tracks connected members, and broadcasts distraction alerts. It also spawns `cloudflared` to expose a public `wss://` URL so clients on different networks can connect without manual port forwarding.
2. **Study Room Client (`src/remote/client.py`):** Runs inside each user's local Focus-Sentinel app (`StudyRoomClient`), connecting to the relay server, sending room/shame events, and forwarding server messages to the TUI and `PomodoroTimer`.

---

## Features & Mechanics

### 1. Room Creation & Joining
* **Create Room (`/create <mins> <sec>`):** Generates a unique 4-character hex room code (e.g., `X9F2`) via `secrets.token_hex(2).upper()` and stores the room's focus duration and penalty duration.
* **Join Room (`/join <ROOM_CODE>`):** Connects a peer to an existing room, automatically syncs their local `PomodoroTimer` to the host's settings (`SYNC_POMODORO`), and updates the room member list (`ROOM_UPDATE`).

### 2. Live Shame Broadcast
* When `ShameMonitor` (`src/vision/monitor.py`) detects a phone during a session:
  1. Evidence (webcam frame + desktop screenshot) is saved locally to `data/shame_gallery/` and logged in SQLite (`distractions` table).
  2. The local timer pauses and applies `penalty_seconds`.
  3. If connected to a room, the client sends a `SHAME_DETECTED` payload to the relay server.
  4. The relay server broadcasts `SHAME_DETECTED` to the room, triggering an alert in every member's TUI activity feed and pausing their timer.

### 3. Synchronized Pomodoro Settings
* When a user joins a room, the server sends `SYNC_POMODORO` so all participants share the same focus duration and distraction penalty.

---

## Communication Protocol (JSON)

### Client ➔ Server

**Connect**
```json
{
  "action": "CONNECT",
  "nickname": "Theo"
}
```

**Create Room**
```json
{
  "action": "CREATE_ROOM",
  "nickname": "Theo",
  "focus_minutes": 25,
  "penalty_seconds": 30
}
```

**Join Room**
```json
{
  "action": "JOIN_ROOM",
  "nickname": "Miruna",
  "room_code": "X9F2"
}
```

**Shame Detected**
```json
{
  "action": "SHAME_DETECTED",
  "room_code": "X9F2",
  "nickname": "Theo"
}
```

### Server ➔ Client

**Room Created**
```json
{
  "code": "ROOM_CREATED",
  "room_code": "X9F2"
}
```

**Sync Pomodoro Settings**
```json
{
  "code": "SYNC_POMODORO",
  "focus_minutes": 25,
  "penalty_seconds": 30
}
```

**Room Member Update**
```json
{
  "code": "ROOM_UPDATE",
  "members": ["Theo", "Miruna"]
}
```

**Shame Broadcast**
```json
{
  "code": "SHAME_DETECTED",
  "responsible": "Theo"
}
```

**Member Left**
```json
{
  "code": "SOMEONE_LEFT",
  "nickname": "Miruna"
}
```

**Room Not Found**
```json
{
  "code": "ROOM_NOT_FOUND"
}
```

---

## TUI Commands for Remote Study

Inside the Focus-Sentinel TUI (`src/ui/tui.py`):

| Command | Description |
| :--- | :--- |
| `/name <nickname>` | Set your display nickname |
| `/connect <uri>` | Connect to the relay server (e.g., `ws://localhost:8765` or `wss://<tunnel>.trycloudflare.com`) |
| `/create <mins> <sec>` | Create a new study room with custom focus minutes and penalty seconds |
| `/join <ROOM_CODE>` | Join an existing 4-character study room |

---

## Running & Deploying the Relay Server

### Prerequisites (for running locally without Docker)
If running `src/remote/server.py` directly on a Linux host, install `cloudflared` so the server can open a public tunnel:

```bash
sudo wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared
sudo chmod +x /usr/local/bin/cloudflared
```

### Docker Deployment

Build the lightweight server image (includes Python, `websockets`, and `cloudflared`):

```bash
docker build -t focus-sentinel-server .
```

Start the server container in the background on port `8765`:

```bash
docker run -d --name focus-relay -p 8765:8765 --restart unless-stopped focus-sentinel-server
```

View live server logs and grab the generated public `wss://...trycloudflare.com` URL:

```bash
docker logs -f focus-relay
```

Stop the running server container:

```bash
docker stop focus-relay
```

Remove the stopped container:

```bash
docker rm focus-relay
```

*(Or stop and remove it in a single command with `docker rm -f focus-relay`.)*

