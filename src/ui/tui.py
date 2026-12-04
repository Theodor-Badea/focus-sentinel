import asyncio
import sys
import time
from pathlib import Path
from typing import ClassVar

sys.path.append(str(Path(__file__).parent.parent))

from PIL import Image
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import (
    Button,
    Checkbox,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    RichLog,
    Static,
)

from core.analytics import FocusAnalytics
from core.cleaner import delete_images
from core.database import DatabaseManager
from core.settings import SettingsManager
from core.structure import SHAME_GALLERY_PATH
from core.task_manager import TaskManager
from remote.client import StudyRoomClient
from vision.monitor import ShameMonitor

SENTINEL_DARK = Theme(
    name="sentinel-dark",
    primary="#2dd4bf",
    secondary="#38bdf8",
    accent="#fbbf24",
    warning="#fbbf24",
    error="#fb7185",
    success="#34d399",
    foreground="#e6edf3",
    background="#0f1419",
    surface="#161e27",
    panel="#1d2733",
    dark=True,
    variables={
        "border": "#2d3b4d",
        "border-blurred": "#243040",
        "footer-background": "#161e27",
        "footer-key-foreground": "#2dd4bf",
        "input-selection-background": "#2dd4bf 30%",
    },
)

SENTINEL_LIGHT = Theme(
    name="sentinel-light",
    primary="#0f766e",
    secondary="#0284c7",
    accent="#d97706",
    warning="#d97706",
    error="#dc2626",
    success="#059669",
    foreground="#0f172a",
    background="#f4f6f9",
    surface="#ffffff",
    panel="#e8edf3",
    dark=False,
    variables={
        "border": "#cbd5e1",
        "border-blurred": "#dbe3ec",
        "footer-background": "#e8edf3",
        "footer-key-foreground": "#0f766e",
        "input-selection-background": "#0f766e 25%",
    },
)


class TaskListItem(ListItem):
    def __init__(self, text: str, done: bool = False, task_id=None):
        super().__init__()
        self.task_id = task_id
        self.task_text = text
        self.done = done
        self._label = Static(self._format_label())

    def compose(self) -> ComposeResult:
        yield self._label

    def _format_label(self) -> str:
        if self.done:
            return f"[strike dim]✓ {self.task_text}[/]"
        return f"○ {self.task_text}"

    def toggle(self) -> None:
        self.done = not self.done
        self._label.update(self._format_label())


class SettingsModal(ModalScreen[dict | None]):
    BINDINGS: ClassVar = [("escape", "cancel", "Cancel")]

    def __init__(self, settings: SettingsManager):
        super().__init__()
        self.settings = settings

    def compose(self) -> ComposeResult:
        with Vertical(id="settings-dialog") as dialog:
            dialog.border_title = "Default Settings"
            dialog.border_subtitle = "Enter to save · Esc to close"
            with VerticalScroll(id="settings-fields"):
                yield Static(
                    f"Finished study sessions: [bold]{self.settings.completed_sessions}[/bold]",
                    id="settings-stats",
                )
                yield Label("Default Nickname:", classes="settings-label")
                yield Input(
                    value=self.settings.nickname,
                    placeholder="Your nickname",
                    id="settings-nickname",
                )
                yield Label("Default Session Length (minutes):", classes="settings-label")
                yield Input(
                    value=str(self.settings.default_focus_minutes),
                    placeholder="25",
                    id="settings-focus-mins",
                )
                yield Label("Default Penalty (seconds):", classes="settings-label")
                yield Input(
                    value=str(self.settings.default_penalty_seconds),
                    placeholder="30",
                    id="settings-penalty-secs",
                )
                yield Checkbox(
                    "Use Light Mode by default",
                    value=(self.settings.theme == "sentinel-light"),
                    id="settings-light-mode",
                )
            yield Static("", id="settings-error")
            with Horizontal(id="settings-actions"):
                yield Button("Save", variant="primary", id="save-settings")
                yield Button("Cancel", id="cancel-settings")

    def on_mount(self) -> None:
        self.query_one("#settings-nickname", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _submit_settings(self) -> None:
        error_label = self.query_one("#settings-error", Static)
        nickname = self.query_one("#settings-nickname", Input).value.strip()
        focus_raw = self.query_one("#settings-focus-mins", Input).value.strip()
        penalty_raw = self.query_one("#settings-penalty-secs", Input).value.strip()
        light_mode = self.query_one("#settings-light-mode", Checkbox).value

        if not nickname:
            error_label.update("[red]Nickname cannot be empty.[/red]")
            return

        try:
            focus_mins = int(focus_raw)
            if focus_mins < 1:
                raise ValueError
        except ValueError:
            error_label.update("[red]Session length must be a whole number >= 1.[/red]")
            return

        try:
            penalty_secs = int(penalty_raw)
            if penalty_secs < 0:
                raise ValueError
        except ValueError:
            error_label.update("[red]Penalty seconds must be a whole number >= 0.[/red]")
            return

        self.dismiss(
            {
                "nickname": nickname,
                "default_focus_minutes": focus_mins,
                "default_penalty_seconds": penalty_secs,
                "theme": "sentinel-light" if light_mode else "sentinel-dark",
            }
        )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._submit_settings()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel-settings":
            self.dismiss(None)
            return

        if event.button.id == "save-settings":
            self._submit_settings()


def _render_terminal_preview(
    image_path: str, max_width: int = 48, max_height: int = 16
) -> Text | str:
    if not image_path or not Path(image_path).is_file():
        return "[yellow]Capture file not found on disk.[/yellow]"

    try:
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
            scale = min(max_width / rgb.width, (max_height * 2) / rgb.height)
            target_w = max(1, int(rgb.width * scale))
            target_h = max(2, int(rgb.height * scale))
            if target_h % 2 != 0:
                target_h = max(2, target_h - 1)
            resized = rgb.resize((target_w, target_h), Image.Resampling.BILINEAR)
            pixels = resized.load()
    except (OSError, ValueError):
        return "[red]Unable to decode capture image.[/red]"

    preview = Text()
    for y in range(0, target_h, 2):
        for x in range(target_w):
            r1, g1, b1 = pixels[x, y]
            r2, g2, b2 = pixels[x, y + 1]
            preview.append("▀", style=f"#{r1:02x}{g1:02x}{b1:02x} on #{r2:02x}{g2:02x}{b2:02x}")
        if y + 2 < target_h:
            preview.append("\n")
    return preview


class ShameListItem(ListItem):
    def __init__(self, record: dict):
        super().__init__()
        self.record = record
        has_file = record["camera_exists"] or record["desktop_exists"]
        marker = "●" if has_file else "○"
        label = (
            f"{marker} #{record['id']} · {record['nickname']} "
            f"(S#{record['session_id']})"
        )
        self._label = Static(label)

    def compose(self) -> ComposeResult:
        yield self._label


class WallOfShameModal(ModalScreen[None]):
    BINDINGS: ClassVar = [
        ("escape", "close", "Close"),
        ("v", "toggle_view", "Cam/Desktop"),
    ]

    def __init__(self, db: DatabaseManager):
        super().__init__()
        self.db = db
        self.records: list[dict] = []
        self.view_mode = "camera"

    def compose(self) -> ComposeResult:
        with Vertical(id="shame-dialog") as dialog:
            dialog.border_title = "Wall of Shame Gallery"
            dialog.border_subtitle = str(SHAME_GALLERY_PATH)
            with Horizontal(id="shame-body"):
                with Vertical(id="shame-list-pane") as list_pane:
                    list_pane.border_title = "Incidents"
                    yield ListView(id="shame-list")
                with Vertical(id="shame-preview-pane") as preview_pane:
                    preview_pane.border_title = "Capture Preview"
                    yield Static(id="shame-meta")
                    with VerticalScroll(id="shame-preview-scroll"):
                        yield Static(id="shame-preview")
            with Horizontal(id="shame-actions"):
                yield Button("Switch View (Cam/Desktop)", id="shame-toggle-view")
                yield Button("Refresh", id="shame-refresh")
                yield Button("Delete Entry", variant="error", id="shame-delete")
                yield Button("Close", variant="primary", id="shame-close")

    async def on_mount(self) -> None:
        await self._load_records()
        self.query_one("#shame-list", ListView).focus()

    async def _load_records(self) -> None:
        self.records = self.db.get_distractions()
        dialog = self.query_one("#shame-dialog", Vertical)
        dialog.border_subtitle = f"{len(self.records)} captures · {SHAME_GALLERY_PATH}"

        shame_list = self.query_one("#shame-list", ListView)
        await shame_list.clear()
        for record in self.records:
            shame_list.append(ShameListItem(record))

        if self.records:
            shame_list.index = 0
            self._show_record(self.records[0])
        else:
            self._show_empty()

    def _get_selected_record(self) -> dict | None:
        shame_list = self.query_one("#shame-list", ListView)
        item = shame_list.highlighted_child
        if isinstance(item, ShameListItem):
            return item.record
        return None

    def _show_empty(self) -> None:
        preview_pane = self.query_one("#shame-preview-pane", Vertical)
        preview_pane.border_subtitle = "Empty"
        self.query_one("#shame-meta", Static).update(
            f"Directory: [bold]{SHAME_GALLERY_PATH}[/bold]\n"
            "No distractions recorded yet. Keep focusing!"
        )
        self.query_one("#shame-preview", Static).update(
            "[dim]Wall of Shame is clean.[/dim]"
        )

    def _show_record(self, record: dict) -> None:
        preview_pane = self.query_one("#shame-preview-pane", Vertical)
        mode_label = "Webcam" if self.view_mode == "camera" else "Desktop"
        preview_pane.border_subtitle = f"{mode_label} View (press v to switch)"

        cam_status = "[green]OK[/green]" if record["camera_exists"] else "[red]Missing[/red]"
        desk_status = "[green]OK[/green]" if record["desktop_exists"] else "[red]Missing[/red]"
        cam_name = Path(record["camera_image_path"]).name if record["camera_image_path"] else "—"
        desk_name = Path(record["desktop_screenshot_path"]).name if record["desktop_screenshot_path"] else "—"

        self.query_one("#shame-meta", Static).update(
            f"Incident [bold]#{record['id']}[/bold] · "
            f"Session [bold]#{record['session_id']}[/bold] "
            f"({record['nickname']}, {record['planned_minutes']}m, {record['session_status']})\n"
            f"Webcam: [bold]{cam_name}[/bold] {cam_status}  |  "
            f"Desktop: [bold]{desk_name}[/bold] {desk_status}\n"
            f"Folder: [dim]{SHAME_GALLERY_PATH}[/dim]"
        )

        target_path = (
            record["camera_image_path"]
            if self.view_mode == "camera"
            else record["desktop_screenshot_path"]
        )
        self.query_one("#shame-preview", Static).update(
            _render_terminal_preview(target_path)
        )

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if isinstance(event.item, ShameListItem):
            self._show_record(event.item.record)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if isinstance(event.item, ShameListItem):
            self._show_record(event.item.record)

    def action_toggle_view(self) -> None:
        self.view_mode = "desktop" if self.view_mode == "camera" else "camera"
        record = self._get_selected_record()
        if record:
            self._show_record(record)

    def action_close(self) -> None:
        self.dismiss(None)

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "shame-close":
            self.dismiss(None)
        elif btn_id == "shame-toggle-view":
            self.action_toggle_view()
        elif btn_id == "shame-refresh":
            await self._load_records()
        elif btn_id == "shame-delete":
            record = self._get_selected_record()
            if record is not None:
                deleted = self.db.delete_distraction(record["id"])
                if deleted:
                    delete_images(
                        [
                            deleted["camera_image_path"],
                            deleted["desktop_screenshot_path"],
                        ]
                    )
                await self._load_records()


class FocusSentinelTUI(App):
    TITLE = "FocusSentinel"
    CSS_PATH = "tui.tcss"

    BINDINGS: ClassVar = [
        ("ctrl+c", "quit", "Quit"),
        ("q", "quit", "Quit"),
        ("s", "start_timer", "Start/Resume"),
        ("p", "pause_timer", "Pause"),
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
        self.current_session_id = None
        self.client.log_callback = self.log_event
        self.client.state_callback = self.refresh_room_panel
        self.client.on_remote_start = self._handle_remote_start
        self.client.on_remote_stop = self._handle_remote_stop
        self.client.on_room_sync = self._handle_room_sync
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
                    yield RichLog(id="activity-log", markup=True, wrap=True)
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

        self._update_subtitle()
        self.refresh_room_panel()
        self.update_timer_ui()

        self.log_event(f"[bold cyan]Welcome, {self.client.nickname}![/bold cyan]")
        self.log_event(
            f"Finished sessions: [bold]{self.settings.completed_sessions}[/bold] · "
            "Type [bold]/help[/bold] or [bold]/settings[/bold] (press [bold]o[/bold]) for defaults."
        )
        self.set_interval(1.0, self.update_timer_ui)

    def _update_subtitle(self) -> None:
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
            penalty_secs = self.client.timer.penalty_seconds
            room_card.border_subtitle = f"Room {self.client.room_code} · {len(members)} online"
            status_widget.update(
                f"Focus: [bold]{focus_mins}m[/bold]  |  Penalty: [bold]+{penalty_secs}s[/bold]"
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

        self._update_subtitle()

    def log_event(self, message: str) -> None:
        if not self.is_mounted:
            return
        try:
            self._main_screen().query_one("#activity-log", RichLog).write(message)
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

        for cls in ("state-idle", "state-focus", "state-paused", "state-completed"):
            timer_card.remove_class(cls)
        timer_card.add_class(f"state-{state.lower()}")

        self._update_subtitle()

    def _start_local_session(self, remaining_seconds: int | None = None) -> None:
        if remaining_seconds is not None:
            planned_mins = max(1, (remaining_seconds + 59) // 60)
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

        self.monitor.start(self.current_session_id)
        self.update_timer_ui()

    async def _stop_local_session(self) -> None:
        await self.monitor.stop()
        if self.current_session_id is not None:
            if self.client.timer.state != "COMPLETED":
                self.db.stop_session(self.current_session_id)
            self.current_session_id = None
        self.client.timer.stop()
        self.update_timer_ui()

    def _handle_remote_start(self) -> None:
        if self.client.timer.state != "FOCUS":
            self._start_local_session()

    def _handle_remote_stop(self) -> None:
        asyncio.create_task(self._stop_local_session())

    def _handle_room_sync(self, timer_running: bool, remaining_seconds: int) -> None:
        if timer_running and remaining_seconds > 0 and self.client.timer.state != "FOCUS":
            self.log_event(
                f"[cyan]Room session already active — syncing to {remaining_seconds // 60:02d}:{remaining_seconds % 60:02d}.[/cyan]"
            )
            self._start_local_session(remaining_seconds=remaining_seconds)

    def action_toggle_theme(self) -> None:
        new_theme = (
            "sentinel-light" if self.theme == "sentinel-dark" else "sentinel-dark"
        )
        self.theme = new_theme
        self.settings.update(theme=new_theme)
        self._update_subtitle()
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

        if self.client.timer.state in ("IDLE", "COMPLETED") and not self.client.room_code:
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
            f"penalty=[bold]{self.settings.default_penalty_seconds}s[/bold]"
        )

    def action_open_settings(self) -> None:
        self.push_screen(SettingsModal(self.settings), self._apply_settings_result)

    def action_open_shame_wall(self) -> None:
        self.push_screen(WallOfShameModal(self.db))

    def action_focus_input(self) -> None:
        self.query_one("#command-input", Input).focus()

    def action_start_timer(self) -> None:
        if self.client.room_code and not getattr(self.client, "is_host", False):
            self.log_event(
                "[yellow]Only the room host can start the shared room timer.[/yellow]"
            )
            return

        if self.client.timer.state == "PAUSED":
            self.client.timer.resume(manual=True)
        elif self.client.timer.state != "FOCUS":
            self._start_local_session()
            if self.client.room_code and getattr(self.client, "is_host", False):
                asyncio.create_task(self.client.send_start_timer())
        self.update_timer_ui()

    def action_pause_timer(self) -> None:
        if self.client.timer.state == "FOCUS":
            self.client.timer.pause()
        elif self.client.timer.state == "PAUSED":
            self.client.timer.resume(manual=True)
        self.update_timer_ui()

    async def action_stop_timer(self) -> None:
        if self.client.room_code and not getattr(self.client, "is_host", False):
            self.log_event(
                "[yellow]Only the room host can stop the shared room timer.[/yellow]"
            )
            return

        await self._stop_local_session()
        if self.client.room_code and getattr(self.client, "is_host", False):
            await self.client.send_stop_timer()

    def _find_task_by_name(self, query: str) -> TaskListItem | None:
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

    async def _sync_task_list_from_db(self) -> None:
        task_list = self.query_one("#task-list", ListView)
        await task_list.clear()
        for task in self.task_manager.get_all_tasks():
            is_done = task["status"] == "COMPLETED"
            task_list.append(
                TaskListItem(task["title"], done=is_done, task_id=task["id"])
            )

    def _toggle_task_item(self, item: TaskListItem) -> None:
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
        if isinstance(event.item, TaskListItem):
            self._toggle_task_item(event.item)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        cmd = event.value.strip()
        event.input.clear()
        if not cmd:
            return

        parts = cmd.split(maxsplit=1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        if command == "/help":
            self.log_event("[bold cyan]--- Available Commands ---[/]")
            self.log_event("  [green]/start[/]               - Start or resume focus session")
            self.log_event("  [green]/pause[/]               - Pause active focus timer")
            self.log_event("  [green]/resume[/]              - Resume paused focus timer")
            self.log_event("  [green]/stop[/]                - Stop and reset focus timer")
            self.log_event("  [green]/task <desc>[/]         - Add a task to your list")
            self.log_event("  [green]/tasks \\[status][/]      - List tasks (all, pending, or completed)")
            self.log_event("  [green]/done <name>[/]         - Toggle a task as done/undone by name")
            self.log_event("  [green]/remove <name>[/]       - Remove a task by name")
            self.log_event("  [green]/clear[/]               - Remove all completed tasks")
            self.log_event("  [green]/stats \\[all][/]         - Show focus and task analytics")
            self.log_event("  [green]/shame[/]               - Open Wall of Shame gallery")
            self.log_event("  [green]/name <name>[/]         - Change your nickname")
            self.log_event("  [green]/settings[/]            - Open mini menu for default settings & stats")
            self.log_event("  [green]/theme \\[light|dark][/]  - Switch or toggle Light/Dark mode")
            self.log_event("  [green]/connect \\[uri][/]       - Connect to relay server (default ws://localhost:8765)")
            self.log_event("  [green]/disconnect[/]          - Disconnect from relay server")
            self.log_event("  [green]/create <mins> <sec>[/] - Create a multiplayer study room")
            # TODO - add room password option
            self.log_event("  [green]/join <code>[/]         - Join an existing 4-character room")
            # TODO - add break duration option
            self.log_event("  [green]/help[/]                - Show this help menu")
            self.log_event("  [green]/quit[/]                - Exit application")

        elif command == "/start":
            self.action_start_timer()

        elif command == "/pause":
            if self.client.timer.state == "FOCUS":
                self.client.timer.pause()
                self.update_timer_ui()
            else:
                self.log_event("[yellow]Timer is not running in FOCUS mode.[/yellow]")

        elif command == "/resume":
            if self.client.timer.state == "PAUSED":
                self.client.timer.resume(manual=True)
                self.update_timer_ui()
            else:
                self.log_event("[yellow]Timer is not paused.[/yellow]")

        elif command in ("/stop", "/reset"):
            if self.client.timer.state != "IDLE" or self.current_session_id is not None:
                await self.action_stop_timer()
            else:
                self.client.timer.stop()
                self.update_timer_ui()

        elif command == "/task":
            title = args.strip()
            if title:
                try:
                    task_id = self.task_manager.add_task(title)
                except ValueError as e:
                    self.log_event(f"[red]{e}[/red]")
                    return
                task_list = self.query_one("#task-list", ListView)
                task_list.append(TaskListItem(title, done=False, task_id=task_id))
                self.log_event(f"Added task: [bold]{title}[/bold]")
            else:
                self.log_event("[red]Usage: /task <description>[/red]")

        elif command == "/tasks":
            status_arg = args.strip().upper()
            if status_arg in ("", "ALL"):
                status_filter = None
                header = "All Tasks"
                await self._sync_task_list_from_db()
            elif status_arg in ("PENDING", "COMPLETED"):
                status_filter = status_arg
                header = f"{status_arg.title()} Tasks"
            else:
                self.log_event("[red]Usage: /tasks \\[pending|completed][/red]")
                return

            tasks = self.task_manager.get_all_tasks(status=status_filter)
            self.log_event(f"[bold cyan]--- {header} ({len(tasks)}) ---[/]")
            if not tasks:
                self.log_event("  [dim]No tasks found.[/dim]")
            else:
                for task in tasks:
                    mark = "✓" if task["status"] == "COMPLETED" else "○"
                    self.log_event(f"  {mark} [bold]{task['title']}[/bold] [dim](#{task['id']})[/dim]")

        elif command == "/done":
            if not args.strip():
                self.log_event("[red]Usage: /done <task_name>[/red]")
            else:
                target = self._find_task_by_name(args)
                if target:
                    self._toggle_task_item(target)

        elif command in ("/remove", "/delete"):
            if not args.strip():
                self.log_event(f"[red]Usage: {command} <task_name>[/red]")
            else:
                target = self._find_task_by_name(args)
                if target:
                    task_name = target.task_text
                    if target.task_id is not None:
                        self.task_manager.delete_task(target.task_id)
                    await target.remove()
                    self.log_event(f"[green]Removed task:[/] {task_name}")

        elif command == "/clear":
            task_list = self.query_one("#task-list", ListView)
            done_items = [
                item for item in task_list.children
                if isinstance(item, TaskListItem) and item.done
            ]
            if not done_items:
                self.log_event("[yellow]No completed tasks to clear.[/yellow]")
            else:
                for item in done_items:
                    await item.remove()
                self.task_manager.clear_completed_tasks()
                self.log_event(f"[green]Cleared {len(done_items)} completed task(s).[/green]")

        elif command == "/stats":
            report = self.analytics.get_summary_report(self.client.nickname)
            self.log_event(
                f"[bold cyan]--- Focus Analytics ({self.client.nickname}) ---[/]"
            )
            self.log_event(
                f"  Sessions: [bold]{report['completed_sessions']}/{report['total_sessions']}[/] completed "
                f"([green]{report['total_planned_minutes']} min[/])"
            )
            self.log_event(
                f"  Clean sessions: [bold]{report['clean_sessions']}[/] | "
                f"Distractions: [bold]{report['total_distractions']}[/] "
                f"(avg {report['avg_distractions_per_session']}/session)"
            )
            self.log_event(
                f"  Tasks: [bold]{report['completed_tasks']}/{report['total_tasks']}[/] completed "
                f"([green]{report['completion_rate']}%[/]) | "
                f"Est. Pomodoros: [bold]{report['total_estimated_pomodoros']}[/]"
            )
            self.log_event(f"  Focus Score: [bold green]{report['focus_score']}%[/]")

        elif command == "/shame":
            self.action_open_shame_wall()

        elif command == "/name":
            if args:
                name = args.strip()
                self.client.set_local_nickname(name)
                self.settings.update(nickname=name)
                if self.client.websocket:
                    await self.client.send_nickname_update()
                self.refresh_room_panel()
                self.log_event(f"[green]Nickname changed to {name}[/green]")
            else:
                self.log_event("[red]Usage: /name <name>[/red]")

        elif command == "/settings":
            self.action_open_settings()

        elif command == "/theme":
            choice = args.strip().lower()
            if choice in ("", "toggle"):
                self.action_toggle_theme()
            elif choice == "light":
                self.theme = "sentinel-light"
                self.settings.update(theme="sentinel-light")
                self._update_subtitle()
                self.log_event("[cyan]Switched to Light mode.[/cyan]")
            elif choice == "dark":
                self.theme = "sentinel-dark"
                self.settings.update(theme="sentinel-dark")
                self._update_subtitle()
                self.log_event("[cyan]Switched to Dark mode.[/cyan]")
            else:
                self.log_event("[red]Usage: /theme [light|dark][/red]")

        elif command == "/connect":
            uri = args.strip() or "ws://localhost:8765"
            self.log_event(f"[cyan]Connecting to relay server at {uri}...[/cyan]")
            action_payload = {
                "action": "CONNECT",
                "nickname": self.client.nickname,
            }
            await self.client.connect(uri, action_payload)
            self.refresh_room_panel()

        elif command == "/disconnect":
            await self.client.disconnect()
            self.refresh_room_panel()
            self.log_event("[yellow]Disconnected from relay server.[/yellow]")

        elif command == "/create":
            durations = args.split()
            try:
                focus_m = int(durations[0]) if durations else self.settings.default_focus_minutes
                penalty_s = int(durations[1]) if len(durations) > 1 else self.settings.default_penalty_seconds
                # TODO - add break settings
            except ValueError:
                self.log_event("[red]Usage: /create [focus_minutes] [penalty_seconds][/red]")
                return

            await self.client.create_room(focus_m, penalty_s)
            self.update_timer_ui()
            self.refresh_room_panel()

        elif command == "/join":
            if args:
                await self.client.join_room(args)
            else:
                self.log_event("[red]Usage: /join <ROOM_CODE>[/red]")

        elif command == "/quit":
            await self.monitor.stop()
            if self.current_session_id is not None:
                if self.client.timer.state != "COMPLETED":
                    self.db.stop_session(self.current_session_id)
                else:
                    self.db.complete_session(self.current_session_id)
            self.exit()

        else:
            self.log_event(f"[red]Unknown command:[/red] {command}. Type [bold]/help[/bold] for options.")


if __name__ == "__main__":
    db = DatabaseManager()
    settings = SettingsManager()
    client = StudyRoomClient(nickname=settings.nickname)
    client.sync_settings(
        settings.default_focus_minutes,
        settings.default_penalty_seconds,
    )
    app = FocusSentinelTUI(client, db, settings=settings)
    app.run()
