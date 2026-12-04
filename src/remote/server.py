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

    def _get_remaining_seconds(self, room: dict) -> int:
        """Computes remaining focus seconds for a room based on stored state."""
        total_seconds = room["settings"]["focus_minutes"] * 60
        timer_state = room.get("timer", {"status": "IDLE", "started_at": None})

        if timer_state["status"] != "RUNNING" or timer_state["started_at"] is None:
            return total_seconds

        elapsed = int(time.time() - timer_state["started_at"])
        remaining = max(0, total_seconds - elapsed)
        if remaining == 0:
            timer_state["status"] = "IDLE"
            timer_state["started_at"] = None

        return remaining

    async def broadcast(self, room_code: str, message: dict, exclude_ws=None):
        if room_code not in self.rooms:
            return

        payload = json.dumps(message)
        targets = [
            ws for ws in list(self.rooms[room_code]["clients"]) if ws != exclude_ws
        ]
        if targets:
            await asyncio.gather(
                *(asyncio.wait_for(ws.send(payload), timeout=2.0) for ws in targets),
                return_exceptions=True,
            )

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
                        "timer": {
                            "status": "IDLE",
                            "started_at": None,
                        },
                        "clients": {websocket: nickname},
                    }

                    response = {
                        "code": "ROOM_CREATED",
                        "room_code": current_room,
                        "is_host": True,
                        "members": [nickname],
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

                    remaining_seconds = self._get_remaining_seconds(room)
                    is_running = room["timer"]["status"] == "RUNNING"

                    settings_payload = {
                        "code": "SYNC_POMODORO",
                        "focus_minutes": room["settings"]["focus_minutes"],
                        "break_minutes": room["settings"].get("break_minutes", 5),
                        "penalty_seconds": room["settings"]["penalty_seconds"],
                        "timer_running": is_running,
                        "remaining_seconds": remaining_seconds,
                    }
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
                        if websocket != room.get("host_ws"):
                            await websocket.send(
                                json.dumps(
                                    {
                                        "code": "ERROR",
                                        "message": "Only the room host can start the timer.",
                                    }
                                )
                            )
                            continue

                        room["timer"]["status"] = "RUNNING"
                        room["timer"]["started_at"] = time.time()

                        start_payload = {
                            "code": "START_TIMER",
                            "by": nickname,
                            "focus_minutes": room["settings"]["focus_minutes"],
                            "break_minutes": room["settings"].get("break_minutes", 5),
                            "remaining_seconds": room["settings"]["focus_minutes"] * 60,
                        }
                        await self.broadcast(current_room, start_payload, exclude_ws=websocket)
                        print(f"Timer started in room {current_room} by host {nickname}")

                elif action == "STOP_TIMER":
                    if current_room and current_room in self.rooms:
                        room = self.rooms[current_room]
                        if websocket != room.get("host_ws"):
                            await websocket.send(
                                json.dumps(
                                    {
                                        "code": "ERROR",
                                        "message": "Only the room host can stop the timer.",
                                    }
                                )
                            )
                            continue

                        room["timer"]["status"] = "IDLE"
                        room["timer"]["started_at"] = None

                        stop_payload = {
                            "code": "STOP_TIMER",
                            "by": nickname,
                        }
                        await self.broadcast(current_room, stop_payload, exclude_ws=websocket)
                        print(f"Timer stopped in room {current_room} by host {nickname}")

                elif action == "SHAME_DETECTED":
                    if current_room and current_room in self.rooms:
                        shame_payload = {
                            "code": "SHAME_DETECTED",
                            "responsible": nickname,
                        }
                        await self.broadcast(current_room, shame_payload)
                        print(f"Shame broadcasted for {nickname} in room {current_room}")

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

        await asyncio.Future()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    relay_server = RelayServer(host="0.0.0.0", port=port)
    asyncio.run(relay_server.start())
