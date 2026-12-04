import asyncio
import sys
import time
from pathlib import Path
from typing import ClassVar

sys.path.append(str(Path(__file__).parent.parent))

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import Footer, Header, Input, ListView, RichLog, Static

from core.analytics import FocusAnalytics
from core.database import DatabaseManager
from core.settings import SettingsManager
from core.task_manager import TaskManager
from remote.client import StudyRoomClient
from ui.command_handler import CommandHandler
from ui.settings_modal import SettingsModal
from ui.shame_list_item import ShameListItem
from ui.task_list_item import TaskListItem
from ui.themes import SENTINEL_DARK, SENTINEL_LIGHT
from ui.wall_of_shame_modal import WallOfShameModal
from vision.monitor import ShameMonitor

__all__ = [
    "SENTINEL_DARK",
    "SENTINEL_LIGHT",
    "FocusSentinelTUI",
    "SettingsModal",
    "ShameListItem",
    "TaskListItem",
    "WallOfShameModal",
]


class FocusSentinelTUI(App):
    TITLE = "FocusSentinel"
    CSS_PATH = "tui.tcss"

    BINDINGS: ClassVar = [
        ("ctrl+c", "quit", "Quit"),
        ("q", "quit", "Quit"),
        ("s", "start_timer", "Start/Resume"),
        ("p", "pause_timer", "Pause"),
        ("b", "start_break", "Break"),
        ("x", "stop_timer", "Stop/Reset"),
        ("w", "open_shame_wall", "Wall of Shame"),
        ("t", "toggle_theme", "Light/Dark"),
        ("o", "open_settings", "Settings"),
        ("slash", "focus_input", "Command"),
        ("f", "focus_input", "Command"),
    ]

    def __init__(
        self,
        client: StudyRoomClient,
        db: DatabaseManager,
        settings: SettingsManager | None = None,
    ):
        super().__init__()
        self.register_theme(SENTINEL_DARK)
        self.register_theme(SENTINEL_LIGHT)
        self.settings = settings or SettingsManager()
        self.client = client
        self.db = db
        self.task_manager = TaskManager(db)
        self.analytics = FocusAnalytics(db)
        self.command_handler = CommandHandler(self)
        self.current_session_id = None
        self._last_boundary_at = 0.0
        self.client.log_callback = self.log_event
        self.client.state_callback = self.refresh_room_panel
        self.client.on_timer_state = self._apply_room_timer
        self.client.timer.log_callback = self.log_event
        self.monitor = ShameMonitor(client, db, log_callback=self.log_event)

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main-area"):
            with Vertical(id="left-pane"):
                with Vertical(id="timer-card") as timer_card:
                    timer_card.border_title = "Focus Timer"
                    yield Static("25:00\n[IDLE]", id="timer-box", markup=False)
                with Vertical(id="tasks-card") as tasks_card:
                    tasks_card.border_title = "Tasks"
                    tasks_card.border_subtitle = "/task <name>"
                    yield ListView(id="task-list")
            with Vertical(id="right-pane"):
                with Vertical(id="room-card") as room_card:
                    room_card.border_title = "Study Room"
                    room_card.border_subtitle = "Offline"
                    yield Static(id="room-status")
                    with VerticalScroll(id="room-members-scroll"):
                        yield Static(id="room-members")
                with Vertical(id="feed-card") as feed_card:
                    feed_card.border_title = "Activity & Room Feed"
                    yield RichLog(id="activity-log", markup=True, wrap=True, min_width=1)
        yield Input(
            placeholder="Command (/help, /shame, /settings, /stats, /task, /done, /theme, /connect)...",
            id="command-input",
        )
        yield Footer()

    def on_mount(self) -> None:
        self.theme = self.settings.theme

        task_list = self.query_one("#task-list", ListView)
        saved_tasks = self.task_manager.get_all_tasks()
        for task in saved_tasks:
            is_done = task["status"] == "COMPLETED"
            task_list.append(
                TaskListItem(task["title"], done=is_done, task_id=task["id"])
            )

        self.update_subtitle()
        self.refresh_room_panel()
        self.update_timer_ui()

        self.log_event(f"[bold cyan]Welcome, {self.client.nickname}![/bold cyan]")
        self.log_event(
            f"Finished sessions: [bold]{self.settings.completed_sessions}[/bold] · "
            "Type [bold]/help[/bold] or [bold]/settings[/bold] (press [bold]o[/bold]) for defaults."
        )
        self.set_interval(0.25, self.update_timer_ui)

    def update_subtitle(self) -> None:
        mode = "Light" if self.theme == "sentinel-light" else "Dark"
        if self.client.room_code:
            role = "Host" if getattr(self.client, "is_host", False) else "Peer"
            self.sub_title = f"{self.client.nickname} · Room {self.client.room_code} ({role}) · {mode}"
        elif self.client.websocket:
            self.sub_title = f"{self.client.nickname} · Connected · {mode}"
        else:
            self.sub_title = f"{self.client.nickname} · Offline · {mode}"

    def _main_screen(self):
        return self.screen_stack[0] if self.screen_stack else self.screen

    def refresh_room_panel(self) -> None:
        if not self.is_mounted:
            return
        try:
            screen = self._main_screen()
            room_card = screen.query_one("#room-card", Vertical)
            status_widget = screen.query_one("#room-status", Static)
            members_widget = screen.query_one("#room-members", Static)
        except NoMatches:
            return

        if self.client.room_code:
            members = self.client.members or [self.client.nickname]
            focus_mins = int(self.client.timer.focus_duration // 60)
            break_mins = int(self.client.timer.break_duration // 60)
            penalty_secs = self.client.timer.penalty_seconds
            room_card.border_subtitle = f"Room {self.client.room_code} · {len(members)} online"
            status_widget.update(
                f"Focus: [bold]{focus_mins}m[/bold]  |  Break: [bold]{break_mins}m[/bold]  |  Penalty: [bold]+{penalty_secs}s[/bold]"
            )
            lines = []
            for member in members:
                if member == self.client.nickname:
                    lines.append(f"[bold]● {member}[/bold] [dim](you)[/dim]")
                else:
                    lines.append(f"● {member}")
            members_widget.update("\n".join(lines))
        elif self.client.websocket:
            room_card.border_subtitle = "Connected"
            status_widget.update("Connected to relay — run [bold]/create[/bold] or [bold]/join <code>[/bold]")
            members_widget.update(f"[bold]● {self.client.nickname}[/bold] [dim](you)[/dim]")
        else:
            room_card.border_subtitle = "Offline"
            status_widget.update("Solo mode — run [bold]/connect <ws://uri>[/bold] for study rooms")
            members_widget.update(f"[bold]● {self.client.nickname}[/bold] [dim](you)[/dim]")

        self.update_subtitle()

    def log_event(self, message: str) -> None:
        if not self.is_mounted:
            return
        try:
            log = self._main_screen().query_one("#activity-log", RichLog)
            log.write(message, scroll_end=True)
            log.refresh()
        except NoMatches:
            return

    def update_timer_ui(self) -> None:
        self.client.timer.update_time()
        try:
            screen = self._main_screen()
            timer_card = screen.query_one("#timer-card", Vertical)
            timer_box = screen.query_one("#timer-box", Static)
        except NoMatches:
            return
        time_str = self.client.timer.get_time_string()
        state = self.client.timer.state
        timer_box.update(Text(f"{time_str}\n[{state}]"))

        if state == "COMPLETED" and self.current_session_id is not None:
            self._last_boundary_at = time.monotonic()
            self.db.complete_session(self.current_session_id)
            total_finished = self.settings.increment_completed_sessions()
            self.log_event(
                f"[green]Session #{self.current_session_id} completed! Total finished sessions: {total_finished}.[/green]"
            )
            self.current_session_id = None
            self.monitor.session_id = None

        count = self.settings.completed_sessions
        label = "session" if count == 1 else "sessions"
        timer_card.border_subtitle = f"Finished: {count} {label}"

        for cls in ("state-idle", "state-focus", "state-paused", "state-completed", "state-break"):
            timer_card.remove_class(cls)
        timer_card.add_class(f"state-{state.lower()}")

        self.update_subtitle()

    def _start_local_session(self, remaining_seconds: float | None = None) -> None:
        if remaining_seconds is not None:
            planned_mins = max(1, int((remaining_seconds + 59) // 60))
        else:
            planned_mins = max(1, int(self.client.timer.focus_duration // 60))

        self.current_session_id = self.db.save_new_session(
            self.client.nickname, planned_mins
        )
        self.log_event(
            f"[green]Database session #{self.current_session_id} started ({planned_mins}m).[/green]"
        )

        self.client.timer.start()
        if remaining_seconds is not None:
            self.client.timer.remaining_seconds = remaining_seconds
            self.client.timer.last_check_time = time.time()

        self.update_timer_ui()
        self.refresh()
        self.call_after_refresh(self.monitor.start, self.current_session_id)

    async def _stop_local_session(self) -> None:
        self._last_boundary_at = time.monotonic()
        await self.monitor.stop()
        if self.current_session_id is not None:
            if self.client.timer.state != "COMPLETED":
                self.db.stop_session(self.current_session_id)
            self.current_session_id = None
        self.client.timer.stop()
        self.update_timer_ui()

    async def _begin_local_break(
        self,
        break_minutes: int | None = None,
        remaining_seconds: float | None = None,
    ) -> None:
        await self.monitor.stop()
        if self.current_session_id is not None:
            if self.client.timer.state != "COMPLETED":
                self.db.stop_session(self.current_session_id)
            self.current_session_id = None
        if break_minutes is not None:
            self.client.timer.break_duration = break_minutes * 60
        elif not self.client.room_code:
            self.client.timer.break_duration = self.settings.default_break_minutes * 60
        self.client.timer.start_break(remaining_seconds=remaining_seconds)
        self.update_timer_ui()

    def _sync_timer_remaining(self, remaining_seconds: float) -> None:
        if hasattr(self.client.timer, "sync_remaining"):
            self.client.timer.sync_remaining(remaining_seconds)
        elif self.client.timer.state not in ("IDLE", "COMPLETED"):
            self.client.timer.update_time()
            self.client.timer.remaining_seconds = max(0.0, remaining_seconds)
            self.client.timer.last_check_time = time.time()

    async def _apply_room_timer(
        self,
        status: str,
        remaining_seconds: float,
        manual_paused: bool = False,
        event: str = "sync",
    ) -> None:
        if (
            event == "sync"
            and (time.monotonic() - self._last_boundary_at) < 2.0
            and self.client.timer.state in ("IDLE", "COMPLETED")
            and status in ("FOCUS", "BREAK")
        ):
            return

        if status == "FOCUS":
            if self.client.timer.state == "PAUSED":
                self.client.timer.resume(manual=True)
                self._sync_timer_remaining(remaining_seconds)
            elif self.client.timer.state != "FOCUS":
                self._start_local_session(remaining_seconds=remaining_seconds)
            else:
                self._sync_timer_remaining(remaining_seconds)
        elif status == "PAUSED":
            if self.client.timer.state in ("IDLE", "COMPLETED", "BREAK"):
                self._start_local_session(remaining_seconds=remaining_seconds)
            try:
                self.client.timer.pause(manual=manual_paused)
            except TypeError:
                self.client.timer.pause()
                self.client.timer.manual_paused = manual_paused
            self._sync_timer_remaining(remaining_seconds)
        elif status == "BREAK":
            if self.client.timer.state == "BREAK":
                self._sync_timer_remaining(remaining_seconds)
            else:
                await self._begin_local_break(remaining_seconds=remaining_seconds)
        elif status == "COMPLETED":
            self._last_boundary_at = time.monotonic()
            if hasattr(self.client.timer, "complete"):
                self.client.timer.complete()
            else:
                self.client.timer.remaining_seconds = 0
                self.client.timer.state = "COMPLETED"
        elif status == "IDLE" and (
            self.client.timer.state != "IDLE" or self.current_session_id is not None
        ):
            await self._stop_local_session()

        self.update_timer_ui()

    def _is_room_guest(self, what: str) -> bool:
        if self.client.room_code and not getattr(self.client, "is_host", False):
            self.log_event(
                f"[yellow]Only the room host can {what} the shared room timer.[/yellow]"
            )
            return True
        return False

    def action_toggle_theme(self) -> None:
        new_theme = (
            "sentinel-light" if self.theme == "sentinel-dark" else "sentinel-dark"
        )
        self.theme = new_theme
        self.settings.update(theme=new_theme)
        self.update_subtitle()
        mode_name = "Light" if self.theme == "sentinel-light" else "Dark"
        self.log_event(f"[cyan]Switched to {mode_name} mode.[/cyan]")

    def _apply_settings_result(self, result: dict | None) -> None:
        if not result:
            return
        self.settings.update(**result)
        self.client.set_local_nickname(self.settings.nickname)
        if self.client.websocket:
            asyncio.create_task(self.client.send_nickname_update())
        self.theme = self.settings.theme

        if not self.client.room_code:
            self.client.timer.break_duration = self.settings.default_break_minutes * 60
            if self.client.timer.state in ("IDLE", "COMPLETED"):
                self.client.sync_settings(
                    self.settings.default_focus_minutes,
                    self.settings.default_penalty_seconds,
                )
                if self.client.timer.state == "COMPLETED":
                    self.client.timer.state = "IDLE"
            else:
                self.client.timer.penalty_seconds = self.settings.default_penalty_seconds

        self.refresh_room_panel()
        self.update_timer_ui()
        self.log_event(
            f"[green]Saved defaults:[/] name=[bold]{self.settings.nickname}[/bold], "
            f"focus=[bold]{self.settings.default_focus_minutes}m[/bold], "
            f"break=[bold]{self.settings.default_break_minutes}m[/bold], "
            f"penalty=[bold]{self.settings.default_penalty_seconds}s[/bold]"
        )

    def action_open_settings(self) -> None:
        if self.screen is not self._main_screen():
            return
        self.push_screen(SettingsModal(self.settings), self._apply_settings_result)

    def action_open_shame_wall(self) -> None:
        if self.screen is not self._main_screen():
            return
        self.push_screen(WallOfShameModal(self.db))

    def action_focus_input(self) -> None:
        if self.screen is not self._main_screen():
            return
        self._main_screen().query_one("#command-input", Input).focus()

    def on_key(self, event) -> None:
        if self.screen is not self._main_screen():
            return
        if event.key == "escape" and isinstance(self.focused, Input):
            self._main_screen().query_one("#task-list", ListView).focus()
            event.stop()

    def action_start_timer(self) -> None:
        if self.screen is not self._main_screen():
            return
        if self._is_room_guest("start"):
            return

        if self.client.room_code:
            if self.client.timer.state == "PAUSED":
                if hasattr(self.client, "send_resume_timer"):
                    asyncio.create_task(self.client.send_resume_timer())
            elif self.client.timer.state != "FOCUS":
                asyncio.create_task(self.client.send_start_timer())
            return

        if self.client.timer.state == "PAUSED":
            self.client.timer.resume(manual=True)
        elif self.client.timer.state != "FOCUS":
            self._start_local_session()
        self.update_timer_ui()

    def action_pause_timer(self) -> None:
        if self.screen is not self._main_screen():
            return
        if self._is_room_guest("pause"):
            return

        if self.client.room_code:
            if self.client.timer.state == "FOCUS" and hasattr(
                self.client, "send_pause_timer"
            ):
                asyncio.create_task(self.client.send_pause_timer())
            elif self.client.timer.state == "PAUSED" and hasattr(
                self.client, "send_resume_timer"
            ):
                asyncio.create_task(self.client.send_resume_timer())
            return

        if self.client.timer.state == "FOCUS":
            self.client.timer.pause()
        elif self.client.timer.state == "PAUSED":
            self.client.timer.resume(manual=True)
        self.update_timer_ui()

    async def action_start_break(self, break_minutes: int | None = None) -> None:
        if self.screen is not self._main_screen():
            return
        if self._is_room_guest("start a break on"):
            return

        if self.client.room_code:
            if break_minutes is not None:
                self.log_event(
                    "[yellow]Using the room's break length instead of custom duration.[/yellow]"
                )
            if hasattr(self.client, "send_start_break"):
                await self.client.send_start_break()
            return

        await self._begin_local_break(break_minutes=break_minutes)

    async def action_stop_timer(self) -> None:
        if self.screen is not self._main_screen():
            return
        if self._is_room_guest("stop"):
            return

        if self.client.room_code:
            await self.client.send_stop_timer()
            return

        await self._stop_local_session()

    def find_task_by_name(self, query: str) -> TaskListItem | None:
        needle = query.strip().lower()
        task_list = self.query_one("#task-list", ListView)
        items = [item for item in task_list.children if isinstance(item, TaskListItem)]

        exact_matches = [item for item in items if item.task_text.lower() == needle]
        if exact_matches:
            return exact_matches[0]

        partial_matches = [item for item in items if needle in item.task_text.lower()]
        if len(partial_matches) == 1:
            return partial_matches[0]
        if len(partial_matches) > 1:
            names = ", ".join(item.task_text for item in partial_matches)
            self.log_event(
                f"[yellow]Multiple tasks match '{query.strip()}': {names}. Please be more specific.[/yellow]"
            )
            return None

        self.log_event(f"[red]No task found matching '{query.strip()}'.[/red]")
        return None

    async def sync_task_list_from_db(self) -> None:
        task_list = self.query_one("#task-list", ListView)
        await task_list.clear()
        for task in self.task_manager.get_all_tasks():
            is_done = task["status"] == "COMPLETED"
            task_list.append(
                TaskListItem(task["title"], done=is_done, task_id=task["id"])
            )

    def toggle_task_item(self, item: TaskListItem) -> None:
        if item.task_id is not None:
            new_status = self.task_manager.toggle_task_status(item.task_id)
            if new_status is not None:
                item.done = new_status == "COMPLETED"
                item._label.update(item._format_label())
        else:
            item.toggle()
        status = "done" if item.done else "not done"
        self.log_event(f"[green]Marked task as {status}:[/] {item.task_text}")

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if self.screen is not self._main_screen():
            return
        if isinstance(event.item, TaskListItem):
            self.toggle_task_item(event.item)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "command-input" or self.screen is not self._main_screen():
            return
        event.input.clear()
        await self.command_handler.execute(event.value)


if __name__ == "__main__":
    db = DatabaseManager()
    settings = SettingsManager()
    client = StudyRoomClient(nickname=settings.nickname)
    client.sync_settings(
        settings.default_focus_minutes,
        settings.default_penalty_seconds,
    )
    client.timer.break_duration = settings.default_break_minutes * 60
    app = FocusSentinelTUI(client, db, settings=settings)
    app.run()
