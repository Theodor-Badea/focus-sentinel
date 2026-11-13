import asyncio
import json
import websockets
from core.pomodoro import PomodoroTimer
from remote.handler import handle_server_message

class StudyRoomClient:
    def __init__(self, nickname: str):
        self.nickname = nickname
        self.room_code = None
        self.members = []
        self.websocket = None
        self.timer = PomodoroTimer(focus_minutes = 25, penalty_seconds = 30)

    def sync_settings(self, focus_minutes:int, penalty_seconds: int):
        """Updates the local PomodoroTimer"""
        self.timer.focus_duration = focus_minutes * 60
        self.timer.remaining_seconds = focus_minutes * 60
        self.timer.penalty_seconds = penalty_seconds

    def sync_members(self, members: list):
        """Updates room members"""
        self.members = members

    async def listen_loop(self):
        """Continuously listens for server broadcasts and delegates to the handler"""
        try:
            async for raw_message in self.websocket:
                data = json.loads(raw_message)
                handle_server_message(data, self)
        except websockets.exceptions.ConnectionClosed:
            print("Disconnected from the relay server.")

    async def connect(self, uri: str, action_payload: dict):
        """Connects to the server, sends the initial action, and starts listening in the background."""
        try:
            self.websocket = await websockets.connect(uri)
            
            # Send initial create/join request
            await self.websocket.send(json.dumps(action_payload))
            
            # Start background listener task
            asyncio.create_task(self.listen_loop())
            print(f"Connected to relay server at {uri}")
            
        except Exception as e:
            print(f"Could not connect to relay server: {e}")
            print("Running in offline mode.")
