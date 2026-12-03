import asyncio
import json
import os
import re
import secrets

import websockets


class RelayServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        # In-memory database of active rooms
        self.rooms = {}

    def generate_room_code(self) -> str:
        """Generates a unique 4-character room code."""
        return secrets.token_hex(2).upper()

    async def broadcast(self, room_code: str, message: dict, exclude_ws=None):
        """Broadcasts a JSON payload to all clients in a room except optionally the sender."""
        if room_code not in self.rooms:
            return

        payload = json.dumps(message)
        for ws in self.rooms[room_code]["clients"]:
            if ws != exclude_ws:
                await ws.send(payload)

    async def handle_client(self, websocket):
        """Main event loop for an individual connected client."""
        current_room = None
        nickname = "Anonymous"

        try:
            async for raw_message in websocket:
                data = json.loads(raw_message)
                action = data.get("action")

                # CONNECT to server
                if action == "CONNECT":
                    uri = data.get("uri", "")
                    nickname = data.get("nickname", "Anonymous")
                    print(f"Client {nickname} connected")

                # CREATE ROOM
                elif action == "CREATE_ROOM":
                    nickname = data.get("nickname", "Host")
                    focus_mins = data.get("focus_minutes", 25)
                    penalty_secs = data.get("penalty_seconds", 30)
                    # TODO - get the break settings

                    current_room = self.generate_room_code()

                    # Initialize room state structure
                    self.rooms[current_room] = {
                        "settings": {
                            "focus_minutes": focus_mins,
                            "penalty_seconds": penalty_secs,
                        },
                        "clients": {websocket: nickname},
                    }
                    # TODO - add break details to room settings

                    response = {
                        "code": "ROOM_CREATED",
                        "room_code": current_room,
                        "members": [nickname],
                    }
                    await websocket.send(json.dumps(response))
                    print(f"Room {current_room} created by {nickname}")

                # JOIN ROOM
                elif action == "JOIN_ROOM":
                    nickname = data.get("nickname", "Peer")
                    current_room = data.get("room_code")

                    if current_room not in self.rooms:
                        error_msg = {"code": "ROOM_NOT_FOUND"}
                        await websocket.send(json.dumps(error_msg))
                        continue

                    # Add client to room structure
                    self.rooms[current_room]["clients"][websocket] = nickname

                    # Send current room settings to the joining client so they sync up
                    settings_payload = {
                        "code": "SYNC_POMODORO",
                        "focus_minutes": self.rooms[current_room]["settings"]["focus_minutes"],
                        "penalty_seconds": self.rooms[current_room]["settings"]["penalty_seconds"],
                    }
                    await websocket.send(json.dumps(settings_payload))
                    # TODO - send the break details

                    room_members = list(self.rooms[current_room]["clients"].values())

                    # Send an updated list of users
                    room_update_payload = {
                        "code": "ROOM_UPDATE",
                        "members": room_members,
                    }
                    await self.broadcast(current_room, room_update_payload)
                    print(f"{nickname} joined room {current_room}")
                    print(f"Updated list of room members: {room_members}")

                    # TODO - add a room password

                # SHAME DETECTED
                elif action == "SHAME_DETECTED":
                    if current_room:
                        shame_payload = {
                            "code": "SHAME_DETECTED",
                            "responsible": nickname,
                        }
                        await self.broadcast(current_room, shame_payload)
                        print(f"Shame broadcasted for {nickname} in room {current_room}")

        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            # Cleanup when a user drops connection
            if current_room and current_room in self.rooms:
                if websocket in self.rooms[current_room]["clients"]:
                    # Grab their nickname before deleting them
                    leaving_nickname = self.rooms[current_room]["clients"][websocket]
                    del self.rooms[current_room]["clients"][websocket]

                    # Notify remaining members
                    remaining_members = list(self.rooms[current_room]["clients"].values())
                    left_payload = {
                        "code": "SOMEONE_LEFT",
                        "nickname": leaving_nickname,
                        "members": remaining_members,
                    }
                    await self.broadcast(current_room, left_payload)
                    print(f"{leaving_nickname} left room {current_room}")

                # Delete room entirely if it has no clients left
                if not self.rooms[current_room]["clients"]:
                    del self.rooms[current_room]
                    print(f"Room {current_room} closed (empty).")

    async def start_cloudflare_tunnel(self):
        """Creates the cloudflare tunnel and extracts the URL"""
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
                match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare.com", line_str)
                if match:
                    https_url = match.group(0)
                    wss_url = https_url.replace("https://", "wss://")

                    print(f"Public URL is: {wss_url}")
                    break
        except FileNotFoundError:
            print("cloudflared not found")
        except Exception as e:  # noqa: BLE001
            print(f"Got exception {e} from the tunnel")

    async def start(self):
        server = await websockets.serve(self.handle_client, self.host, self.port)  # noqa: F841
        print(f"Relay server active on ws://{self.host}:{self.port}")

        asyncio.create_task(self.start_cloudflare_tunnel())

        await asyncio.Future()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    relay_server = RelayServer(host="0.0.0.0", port=port)
    asyncio.run(relay_server.start())
