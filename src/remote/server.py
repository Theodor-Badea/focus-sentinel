import asyncio
import json
import os
import re
import secrets
import time

import websockets


class RelayServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self.rooms = {}

    def generate_room_code(self) -> str:
        return secrets.token_hex(2).upper()

    def _new_timer(self) -> dict:
        return {
            "status": "IDLE",
            "ends_at": None,
            "remaining": None,
            "manual_paused": False,
            "distracted": set(),
        }

    def _reset_timer(self, timer: dict, status: str, duration: float | None = None):
        timer["status"] = status
        timer["remaining"] = None
        timer["manual_paused"] = False
        timer["distracted"] = set()
        if duration is None:
            timer["ends_at"] = None
        else:
            timer["ends_at"] = time.time() + duration

    def _advance_timer(self, room: dict):
        """Moves the room to the next state once the end time passed. Returns the event name or None."""
        timer = room["timer"]
        if timer["ends_at"] is None or time.time() < timer["ends_at"]:
            return None

        if timer["status"] == "FOCUS":
            self._reset_timer(timer, "COMPLETED")
            return "completed"
        if timer["status"] == "BREAK":
            self._reset_timer(timer, "IDLE")
            return "break_over"
        return None

    def _remaining_seconds(self, room: dict) -> float:
        timer = room["timer"]
        if timer["status"] == "PAUSED":
            return timer["remaining"]
        if timer["status"] in ("FOCUS", "BREAK"):
            return max(0.0, timer["ends_at"] - time.time())
        if timer["status"] == "COMPLETED":
            return 0.0
        return room["settings"]["focus_minutes"] * 60

    def _timer_snapshot(self, room: dict) -> dict:
        timer = room["timer"]
        waiting_for = [
            room["clients"][ws] for ws in timer["distracted"] if ws in room["clients"]
        ]
        return {
            "status": timer["status"],
            "remaining_seconds": round(self._remaining_seconds(room), 3),
            "manual_paused": timer["manual_paused"],
            "waiting_for": waiting_for,
            "focus_minutes": room["settings"]["focus_minutes"],
            "break_minutes": room["settings"].get("break_minutes", 5),
            "penalty_seconds": room["settings"]["penalty_seconds"],
        }

    def _pause_timer(self, room: dict) -> bool:
        timer = room["timer"]
        if timer["status"] != "FOCUS":
            return False
        timer["remaining"] = self._remaining_seconds(room)
        timer["ends_at"] = None
        timer["status"] = "PAUSED"
        return True

    def _try_resume(self, room: dict) -> bool:
        """Resumes only if the host didn't pause it and nobody is still on their phone."""
        timer = room["timer"]
        if timer["status"] != "PAUSED" or timer["manual_paused"] or timer["distracted"]:
            return False
        timer["ends_at"] = time.time() + timer["remaining"]
        timer["remaining"] = None
        timer["status"] = "FOCUS"
        return True

    async def broadcast_timer(self, room_code: str, event: str, by: str | None = None):
        """Sends the room timer to everyone, host included."""
        if room_code not in self.rooms:
            return

        timer_payload = {"code": "TIMER_STATE", "event": event, "by": by}
        timer_payload.update(self._timer_snapshot(self.rooms[room_code]))
        await self.broadcast(room_code, timer_payload)

    async def _require_host(self, websocket, room: dict, what: str) -> bool:
        if websocket == room.get("host_ws"):
            return True

        await websocket.send(
            json.dumps(
                {
                    "code": "ERROR",
                    "message": f"Only the room host can {what}.",
                }
            )
        )
        return False

    async def _sync_loop(self):
        """Checks the rooms every second, announces finished phases and re-syncs every 5s."""
        ticks = 0
        while True:
            await asyncio.sleep(1)
            ticks += 1
            for room_code, room in list(self.rooms.items()):
                event = self._advance_timer(room)
                if event is None:
                    if ticks % 5 != 0 or room["timer"]["status"] not in ("FOCUS", "PAUSED", "BREAK"):
                        continue
                    event = "sync"

                try:
                    await self.broadcast_timer(room_code, event)
                except websockets.exceptions.ConnectionClosed:
                    pass

    async def broadcast(self, room_code: str, message: dict, exclude_ws=None):
        if room_code not in self.rooms:
            return

        payload = json.dumps(message)
        for ws in list(self.rooms[room_code]["clients"]):
            if ws != exclude_ws:
                await ws.send(payload)

    async def handle_client(self, websocket):
        current_room = None
        nickname = "Anonymous"

        try:
            async for raw_message in websocket:
                data = json.loads(raw_message)
                action = data.get("action")

                if action == "CONNECT":
                    nickname = data.get("nickname", "Anonymous")
                    print(f"Client {nickname} connected")

                elif action == "CREATE_ROOM":
                    nickname = data.get("nickname", "Host")
                    focus_mins = data.get("focus_minutes", 25)
                    break_mins = data.get("break_minutes", 5)
                    penalty_secs = data.get("penalty_seconds", 30)

                    current_room = self.generate_room_code()

                    self.rooms[current_room] = {
                        "host_ws": websocket,
                        "settings": {
                            "focus_minutes": focus_mins,
                            "break_minutes": break_mins,
                            "penalty_seconds": penalty_secs,
                        },
                        "timer": self._new_timer(),
                        "clients": {websocket: nickname},
                    }

                    response = {
                        "code": "ROOM_CREATED",
                        "room_code": current_room,
                        "is_host": True,
                        "members": [nickname],
                        "timer": self._timer_snapshot(self.rooms[current_room]),
                    }
                    await websocket.send(json.dumps(response))
                    print(
                        f"Room {current_room} created by {nickname} "
                        f"({focus_mins}m focus, {break_mins}m break, {penalty_secs}s penalty)"
                    )

                elif action == "JOIN_ROOM":
                    nickname = data.get("nickname", "Peer")
                    current_room = data.get("room_code")

                    if current_room not in self.rooms:
                        error_msg = {"code": "ROOM_NOT_FOUND"}
                        await websocket.send(json.dumps(error_msg))
                        current_room = None
                        continue

                    room = self.rooms[current_room]
                    room["clients"][websocket] = nickname

                    self._advance_timer(room)
                    snapshot = self._timer_snapshot(room)

                    settings_payload = {
                        "code": "SYNC_POMODORO",
                        "timer_running": snapshot["status"] in ("FOCUS", "PAUSED"),
                    }
                    settings_payload.update(snapshot)
                    await websocket.send(json.dumps(settings_payload))

                    room_members = list(room["clients"].values())

                    room_update_payload = {
                        "code": "ROOM_UPDATE",
                        "members": room_members,
                    }
                    await self.broadcast(current_room, room_update_payload)
                    print(f"{nickname} joined room {current_room}")
                    print(f"Updated list of room members: {room_members}")

                    # TODO - add a room password

                elif action == "START_TIMER":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if not await self._require_host(websocket, room, "start the timer"):
                            continue

                        self._reset_timer(
                            room["timer"], "FOCUS", room["settings"]["focus_minutes"] * 60
                        )
                        await self.broadcast_timer(current_room, "start", nickname)
                        print(f"Timer started in room {current_room} by host {nickname}")

                elif action == "STOP_TIMER":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if not await self._require_host(websocket, room, "stop the timer"):
                            continue

                        self._reset_timer(room["timer"], "IDLE")
                        await self.broadcast_timer(current_room, "stop", nickname)
                        print(f"Timer stopped in room {current_room} by host {nickname}")

                elif action == "START_BREAK":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if not await self._require_host(websocket, room, "start a break"):
                            continue

                        break_mins = room["settings"].get("break_minutes", 5)
                        self._reset_timer(room["timer"], "BREAK", break_mins * 60)
                        await self.broadcast_timer(current_room, "break", nickname)
                        print(f"Break ({break_mins}m) started in room {current_room} by host {nickname}")

                elif action == "PAUSE_TIMER":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if not await self._require_host(websocket, room, "pause the timer"):
                            continue

                        self._advance_timer(room)
                        if room["timer"]["status"] not in ("FOCUS", "PAUSED"):
                            await websocket.send(
                                json.dumps(
                                    {
                                        "code": "ERROR",
                                        "message": "The room timer is not running.",
                                    }
                                )
                            )
                            continue

                        room["timer"]["manual_paused"] = True
                        self._pause_timer(room)
                        await self.broadcast_timer(current_room, "pause", nickname)
                        print(f"Timer paused in room {current_room} by host {nickname}")

                elif action == "RESUME_TIMER":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if not await self._require_host(websocket, room, "resume the timer"):
                            continue

                        if room["timer"]["status"] != "PAUSED":
                            await websocket.send(
                                json.dumps(
                                    {
                                        "code": "ERROR",
                                        "message": "The room timer is not paused.",
                                    }
                                )
                            )
                            continue

                        room["timer"]["manual_paused"] = False
                        self._try_resume(room)
                        await self.broadcast_timer(current_room, "resume", nickname)
                        print(f"Timer resumed in room {current_room} by host {nickname}")

                elif action == "SHAME_DETECTED":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        shame_payload = {
                            "code": "SHAME_DETECTED",
                            "responsible": nickname,
                        }
                        # the sender already paused locally, so only tell the others
                        await self.broadcast(current_room, shame_payload, exclude_ws=websocket)
                        print(f"Shame broadcasted for {nickname} in room {current_room}")

                        self._advance_timer(room)
                        timer = room["timer"]
                        if timer["status"] == "FOCUS":
                            self._pause_timer(room)
                            focus_secs = room["settings"]["focus_minutes"] * 60
                            timer["remaining"] = min(
                                timer["remaining"] + room["settings"]["penalty_seconds"],
                                focus_secs,
                            )
                            timer["distracted"].add(websocket)
                            await self.broadcast_timer(current_room, "shame", nickname)
                        elif timer["status"] == "PAUSED":
                            timer["distracted"].add(websocket)
                            await self.broadcast_timer(current_room, "shame_waiting", nickname)

                elif action == "SHAME_CLEARED":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        timer = room["timer"]
                        if websocket in timer["distracted"]:
                            timer["distracted"].discard(websocket)
                            self._try_resume(room)
                            await self.broadcast_timer(current_room, "shame_cleared", nickname)
                            print(f"{nickname} put the phone down in room {current_room}")

                elif action == "CHANGE_NAME":
                    new_name = str(data.get("nickname", "")).strip()
                    if new_name:
                        nickname = new_name
                        if (
                            current_room
                            and current_room in self.rooms
                            and websocket in self.rooms[current_room]["clients"]
                        ):
                            self.rooms[current_room]["clients"][websocket] = nickname
                            room_members = list(
                                self.rooms[current_room]["clients"].values()
                            )
                            await self.broadcast(
                                current_room,
                                {"code": "ROOM_UPDATE", "members": room_members},
                            )

        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            if current_room and current_room in self.rooms:
                room = self.rooms[current_room]
                if websocket in room["clients"]:
                    leaving_nickname = room["clients"][websocket]
                    del room["clients"][websocket]

                    remaining_members = list(room["clients"].values())
                    left_payload = {
                        "code": "SOMEONE_LEFT",
                        "nickname": leaving_nickname,
                        "members": remaining_members,
                    }
                    await self.broadcast(current_room, left_payload)
                    print(f"{leaving_nickname} left room {current_room}")

                    # don't let someone who left keep the room paused forever
                    if websocket in room["timer"]["distracted"]:
                        room["timer"]["distracted"].discard(websocket)
                        self._try_resume(room)
                        await self.broadcast_timer(current_room, "shame_cleared", leaving_nickname)

                if not room["clients"]:
                    del self.rooms[current_room]
                    print(f"Room {current_room} closed (empty).")

    async def start_cloudflare_tunnel(self):
        try:
            process = await asyncio.create_subprocess_exec(
                "cloudflared",
                "tunnel",
                "--url",
                f"http://localhost:{self.port}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            async for line in process.stderr:
                line_str = line.decode().strip()

                # Extract the URL
                match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line_str)
                if match:
                    https_url = match.group(0)
                    wss_url = https_url.replace("https://", "wss://")

                    print(f"Public URL is: {wss_url}")
                    break
        except FileNotFoundError:
            print("cloudflared not found")
        except (OSError, UnicodeDecodeError) as e:
            print(f"Got exception {e} from the tunnel")

    async def start(self):
        await websockets.serve(self.handle_client, self.host, self.port)
        print(f"Relay server active on ws://{self.host}:{self.port}")

        asyncio.create_task(self.start_cloudflare_tunnel())
        asyncio.create_task(self._sync_loop())

        await asyncio.Future()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    relay_server = RelayServer(host="0.0.0.0", port=port)
    asyncio.run(relay_server.start())
