import asyncio
import json
import re
import secrets

import websockets

PORT = 8765

# In-memory database of active rooms
ROOMS = {}

def generate_room_code() -> str:
    """Generates a unique 4-character room code."""
    return secrets.token_hex(2).upper()

async def broadcast(room_code: str, message: dict, exclude_ws=None):
    """Broadcasts a JSON payload to all clients in a room except optionally the sender."""
    if room_code not in ROOMS:
        return
    
    payload = json.dumps(message)
    for ws in ROOMS[room_code]["clients"]:
        if ws != exclude_ws:
            await ws.send(payload)

async def handle_client(websocket):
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
                
                current_room = generate_room_code()
                
                # Initialize room state structure
                ROOMS[current_room] = {
                    "settings": {
                        "focus_minutes": focus_mins,
                        "penalty_seconds": penalty_secs
                    },
                    "clients": {websocket: nickname}
                }
                # TODO  - add break details to room settings
                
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
                
                if current_room not in ROOMS:
                    error_msg = {"code": "ROOM_NOT_FOUND"}
                    await websocket.send(json.dumps(error_msg))
                    continue
                
                # Add client to room structure
                ROOMS[current_room]["clients"][websocket] = nickname
                
                # Send current room settings to the joining client so they sync up
                settings_payload = {
                    "code": "SYNC_POMODORO",
                    "focus_minutes": ROOMS[current_room]["settings"]["focus_minutes"],
                    "penalty_seconds": ROOMS[current_room]["settings"]["penalty_seconds"],
                }
                await websocket.send(json.dumps(settings_payload))
                # TODO - send the break details

                room_members = list(ROOMS[current_room]["clients"].values())

                # Send an upated list of users
                room_update_payload = {
                    "code": "ROOM_UPDATE",
                    "members": room_members
                }
                await broadcast(current_room, room_update_payload)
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
                    await broadcast(current_room, shame_payload)
                    print(f"Shame broadcasted for {nickname} in room {current_room}")

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        # Cleanup when a user drops connection
        if current_room and current_room in ROOMS:
            if websocket in ROOMS[current_room]["clients"]:
                # Grab their nickname before deleting them
                leaving_nickname = ROOMS[current_room]["clients"][websocket]
                del ROOMS[current_room]["clients"][websocket]
                
                # Notify remaining members
                remaining_members = list(ROOMS[current_room]["clients"].values())
                left_payload = {
                    "code": "SOMEONE_LEFT",
                    "nickname": leaving_nickname,
                    "members": remaining_members,
                }
                await broadcast(current_room, left_payload)
                print(f"{leaving_nickname} left room {current_room}")
                
            # Delete room entirely if it has no clients left
            if not ROOMS[current_room]["clients"]:
                del ROOMS[current_room]
                print(f"Room {current_room} closed (empty).")

async def start_cloudflare_tunnel(port: int):
    """Creates the cloudflare tunnel and extracts the URL"""
    try:
        process = await asyncio.create_subprocess_exec("cloudflared", "tunnel", "--url", f"http://localhost:{port}", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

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
    except Exception as e: # noqa: BLE001
        print(f"Got exception {e} from the tunnel")

async def main():
    server = await websockets.serve(handle_client, "localhost", PORT) # noqa: F841
    print(f"Relay server active on ws://localhost:{PORT}")

    asyncio.create_task(start_cloudflare_tunnel(PORT))

    await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
