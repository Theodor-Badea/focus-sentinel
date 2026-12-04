import asyncio
import json

import websockets

from core.pomodoro import PomodoroTimer


class StudyRoomClient:
    def __init__(self, nickname: str):
        self.nickname = nickname
        self.room_code = None
        self.is_host = False
        self.members = []
        self.websocket = None
        self.timer = PomodoroTimer(focus_minutes=25, penalty_seconds=30, break_minutes=5)
        self.log_callback = print
        self.state_callback = None
        self.on_remote_start = None
        self.on_remote_stop = None
        self.on_room_sync = None

    def _notify_state(self):
        if self.state_callback:
            self.state_callback()

    def log(self, message: str):
        self.log_callback(message)

    def sync_settings(
        self,
        focus_minutes: int,
        penalty_seconds: int,
        break_minutes: int | None = None,
    ):
        self.timer.focus_duration = focus_minutes * 60
        if self.timer.state not in ("FOCUS", "PAUSED", "BREAK"):
            self.timer.remaining_seconds = focus_minutes * 60
        self.timer.penalty_seconds = penalty_seconds
        if break_minutes is not None:
            self.timer.break_duration = break_minutes * 60

    def sync_members(self, members: list):
        self.members = members

    async def listen_loop(self):
        """Continuously listens for server broadcasts"""
        try:
            async for raw_message in self.websocket:
                data = json.loads(raw_message)
                self.handle_server_message(data)
        except websockets.exceptions.ConnectionClosed:
            self.websocket = None
            self.room_code = None
            self.is_host = False
            self.members = []
            self._notify_state()
            self.log("[yellow]Disconnected from the relay server.[/yellow]")

    async def disconnect(self):
        if self.websocket:
            await self.websocket.close()
        self.websocket = None
        self.room_code = None
        self.is_host = False
        self.members = []
        self._notify_state()

    async def connect(self, uri: str, action_payload: dict):
        try:
            if self.websocket:
                await self.disconnect()
            self.websocket = await websockets.connect(uri)
            await self.websocket.send(json.dumps(action_payload))
            asyncio.create_task(self.listen_loop())
            self._notify_state()
            self.log(f"[green]Connected to relay server at {uri}[/green]")
        except (websockets.exceptions.WebSocketException, OSError, ValueError) as e:
            self.websocket = None
            self._notify_state()
            self.log(f"[red]Could not connect to relay server: {e}[/red]")
            self.log("[yellow]Running in offline mode.[/yellow]")

    async def create_room(
        self,
        focus_minutes: int,
        penalty_seconds: int,
        break_minutes: int | None = None,
    ):
        if not self.websocket:
            self.log("[red]Not connected to a server. Use /connect first.[/red]")
            return

        effective_break = (
            break_minutes
            if break_minutes is not None
            else max(1, int(self.timer.break_duration // 60))
        )
        self.sync_settings(focus_minutes, penalty_seconds, effective_break)

        payload = {
            "action": "CREATE_ROOM",
            "nickname": self.nickname,
            "focus_minutes": focus_minutes,
            "break_minutes": effective_break,
            "penalty_seconds": penalty_seconds,
        }
        await self.websocket.send(json.dumps(payload))
        self.log(
            f"[green]Requested room creation ({focus_minutes}m focus / {effective_break}m break)...[/green]"
        )

    async def join_room(self, room_code: str):
        if not self.websocket:
            self.log("[red]Not connected to a server. Use /connect first.[/red]")
            return

        self.is_host = False
        self.room_code = room_code.strip().upper()
        payload = {
            "action": "JOIN_ROOM",
            "nickname": self.nickname,
            "room_code": self.room_code,
        }
        await self.websocket.send(json.dumps(payload))
        self.log(f"[green]Joining room {self.room_code}...[/green]")

    async def send_start_timer(self):
        if not self.websocket or not self.room_code:
            return
        payload = {
            "action": "START_TIMER",
            "room_code": self.room_code,
            "nickname": self.nickname,
        }
        await self.websocket.send(json.dumps(payload))

    async def send_stop_timer(self):
        if not self.websocket or not self.room_code:
            return
        payload = {
            "action": "STOP_TIMER",
            "room_code": self.room_code,
            "nickname": self.nickname,
        }
        await self.websocket.send(json.dumps(payload))

    def set_local_nickname(self, new_nickname: str) -> str:
        clean_name = new_nickname.strip()
        if not clean_name:
            return self.nickname
        old_name = self.nickname
        self.nickname = clean_name
        if old_name in self.members:
            self.members = [
                clean_name if m == old_name else m for m in self.members
            ]
        self._notify_state()
        return clean_name

    async def send_nickname_update(self):
        if self.websocket:
            payload = {
                "action": "CHANGE_NAME",
                "nickname": self.nickname,
            }
            await self.websocket.send(json.dumps(payload))

    async def change_nickname(self, new_nickname: str):
        if new_nickname.strip():
            self.set_local_nickname(new_nickname)
            await self.send_nickname_update()

    def handle_server_message(self, data: dict):
        code = data.get("code")

        if code == "ROOM_CREATED":
            self.room_code = data.get("room_code")
            self.is_host = data.get("is_host", True)
            self.members = data.get("members", [self.nickname])
            self._notify_state()
            self.log_callback(
                f"[green]Room created successfully! Room Code: [bold]{self.room_code}[/bold] (Host)[/green]"
            )

        elif code == "ROOM_NOT_FOUND":
            self.room_code = None
            self.is_host = False
            self.members = []
            self._notify_state()
            self.log_callback("[red]Room not found. Check the 4-character code and try again.[/red]")

        elif code == "SYNC_POMODORO":
            focus_minutes = data.get("focus_minutes", 25)
            break_minutes = data.get("break_minutes", 5)
            penalty_seconds = data.get("penalty_seconds", 30)
            timer_running = data.get("timer_running", False)
            remaining_seconds = data.get("remaining_seconds", focus_minutes * 60)

            self.sync_settings(focus_minutes, penalty_seconds, break_minutes)
            self._notify_state()
            self.log_callback(
                f"[blue]Pomodoro synced: {focus_minutes}m focus | {break_minutes}m break | {penalty_seconds}s penalty[/blue]"
            )

            if self.on_room_sync:
                self.on_room_sync(timer_running, remaining_seconds)

        elif code == "START_TIMER":
            by = data.get("by", "Host")
            focus_minutes = data.get("focus_minutes")
            break_minutes = data.get("break_minutes")
            if focus_minutes is not None:
                self.timer.focus_duration = focus_minutes * 60
            if break_minutes is not None:
                self.timer.break_duration = break_minutes * 60
            self._notify_state()
            self.log_callback(f"[green]Room timer started by {by}![/green]")
            if self.on_remote_start:
                self.on_remote_start()

        elif code == "STOP_TIMER":
            by = data.get("by", "Host")
            self._notify_state()
            self.log_callback(f"[yellow]Room timer stopped by {by}.[/yellow]")
            if self.on_remote_stop:
                self.on_remote_stop()

        elif code == "ROOM_UPDATE":
            self.members = data.get("members", [])
            self._notify_state()
            self.log_callback(f"[cyan]Room members updated: {', '.join(self.members)}[/cyan]")

        elif code == "SOMEONE_LEFT":
            leaving = data.get("nickname", "Someone")
            if "members" in data:
                self.members = data["members"]
            elif leaving in self.members:
                self.members = [m for m in self.members if m != leaving]
            self._notify_state()
            self.log_callback(f"[yellow]{leaving} left the room.[/yellow]")

        elif code == "SHAME_DETECTED":
            responsible = data.get("responsible", "Someone")
            self.log_callback(f"[bold red]ALERT: {responsible} got caught using their phone![/bold red]")
            self.timer.pause_for_distraction()

        elif code == "ERROR":
            msg = data.get("message", "Unknown server error")
            self.log_callback(f"[red]{msg}[/red]")
