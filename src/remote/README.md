<!--TODO update readme after the implementation-->
# FocusSentinel: Remote Study Rooms

Turn anti-distraction monitoring into a high-stakes, multiplayer accountability game. **Remote Study Rooms** allow you and your friends to join a shared room, synchronize study timers, track focus stats, and instantly expose anyone who breaks focus.

---

## Core Goals

* **Peer Accountability:** Leverage real-time social pressure to eliminate phone checks during study sessions.
* **Instant Exposing:** Broadcast live alerts (with optional audio cues and screen captures) to the room the instant someone is caught with their phone.
* **Low Overhead & Cross-Platform:** Keep network communication light using asynchronous WebSockets (`asyncio`) carrying simple JSON payloads.

---

## System Architecture

The remote feature operates using a **Client-Relay Server model**:

```
 [ Client: User A ] ──┐
                      ├── WebSocket ──> [ Central Relay Server ]
 [ Client: User B ] ──┘                      (Room Router)
```

1. **Relay Server:** A lightweight server responsible for managing active rooms, routing room codes, and relaying events between connected peers.
2. **Local Client (FocusSentinel):** Runs locally on each user's machine, handling YOLO phone detection, webcam/screen capture, and communicating state changes to the relay server.

---

## Features & Mechanics

### 1. Room Creation & Joining
* **Host Room:** Creates a room and receives a unique 4-character code (e.g., `X9F2`) generated using Python's `secrets` module.
* **Join Room:** Enter a room code along with a nickname to sync with your group.

### 2. Live "Shame Broadcast"
* When `detect_phone()` triggers locally:
  1. The client sends a `PHONE_CAUGHT` event to the relay server.
  2. The server broadcasts the event to all room members.
  3. Every room member's local app displays a warning banner and plays a sound effect (e.g., sad trombone, buzzer).

### 3. Synchronized Pomodoro Timers
* The room creator sets study/break intervals (e.g., 25 min study / 5 min break).
* **Focus State Enforcement:** Phone detection triggers penalties *only* during active study blocks; break blocks safely ignore phone usage.

### 4. "Pardon" Voting System (Phase 2)
* When a user is caught, room members get a 10-second prompt to vote `Guilty` or `Pardon` (e.g., if the user was just changing a Spotify song).
* If a majority votes `Pardon`, the infraction penalty is waived.

---

## Communication Protocol (JSON Draft)

### Client ➔ Server: Join Room
```json
{
  "action": "JOIN_ROOM",
  "room_code": "X9F2",
  "nickname": "Theo"
}
```

### Client ➔ Server: Infraction Detected
```json
{
  "action": "SHAME_DETECTED",
  "room_code": "X9F2",
  "nickname": "Theo",
  "timestamp": "2026-11-10T00:00:00Z"
}
```

### Server ➔ Client: Broadcast Infraction
```json
{
  "event": "SHAME_BROADCAST",
  "nickname": "Theo",
  "timestamp": "2026-11-10T00:00:00Z",
  "infraction_count": 3
}
```

---

## Implementation Plan

- [ ] **Phase 1:** Build standalone `asyncio` WebSocket relay server (`server.py`) and basic client connection wrapper.
- [ ] **Phase 2:** Integrate client event triggering with local YOLO phone detection engine (`vision/detector.py`).
- [ ] **Phase 3:** Synchronize Pomodoro timer state across all connected room clients.
- [ ] **Phase 4:** Connect TUI interface for live room rendering, peer lists, and scoreboards.

<!-- the final version works like this, actually used -->
# ACTUAL FACTS:
## What needs to be installed
```bash
sudo wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared
sudo chmod +x /usr/local/bin/cloudflared
```
