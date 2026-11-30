import sys
from pathlib import Path
from typing import ClassVar

sys.path.append(str(Path(__file__).parent.parent))

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Input, ListItem, ListView, RichLog, Static

from core.analytics import FocusAnalytics
from core.database import DatabaseManager
from core.task_manager import TaskManager
from remote.client import StudyRoomClient
from vision.monitor import ShameMonitor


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
            return f"[strike dim][x] {self.task_text}[/]"
        return f"[ ] {self.task_text}"

    def toggle(self) -> None:
        self.done = not self.done
        self._label.update(self._format_label())


class FocusSentinelTUI(App):
    CSS_PATH = "tui.tcss"

    BINDINGS: ClassVar = [
        ("ctrl+c", "quit", "Quit"),
        ("q", "quit", "Quit"),
        ("s", "start_timer", "Start Focus Session"),
        ("slash", "focus_input", "Focus Command Bar"),
        ("f", "focus_input", "Focus Command Bar"),
    ]

    def __init__(self, client: StudyRoomClient, db: DatabaseManager):
        super().__init__()
        self.client = client
        self.db = db
        self.task_manager = TaskManager(db)
        self.analytics = FocusAnalytics(db)
        self.current_session_id = None
        self.client.log_callback = self.log_event
        self.client.timer.log_callback = self.log_event
        self.monitor = ShameMonitor(client, db, log_callback=self.log_event)

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main-area"):
            with Vertical(id="left-pane"):
                yield Static("25:00 [IDLE]", id="timer-box")
                yield Static("\n[b]Tasks[/b] (type /task <name>)")
                yield ListView(id="task-list")
            with Vertical(id="right-pane"):
                yield Static("[b]Live Activity & Room Feed[/b]")
                yield RichLog(id="activity-log", markup=True, wrap=True)
        yield Input(
            placeholder="Type /help for available commands...",
            id="command-input",
        )
        yield Footer()

    def on_mount(self) -> None:
        # Set the live subtitle in the header bar
        self.sub_title = f"User: {self.client.nickname}"

        # Load saved tasks from the database
        task_list = self.query_one("#task-list", ListView)
        saved_tasks = self.task_manager.get_all_tasks()
        for task in saved_tasks:
            is_done = task["status"] == "COMPLETED"
            task_list.append(
                TaskListItem(task["title"], done=is_done, task_id=task["id"])
            )

        self.log_event(f"[mauve]Welcome, {self.client.nickname}![/mauve]")
        self.log_event("Type [bold]/help[/bold] to see all available commands.")
        self.set_interval(1.0, self.update_timer_ui)

    def log_event(self, message: str) -> None:
        self.query_one("#activity-log", RichLog).write(message)

    def update_timer_ui(self) -> None:
        self.client.timer.update_time()
        timer_box = self.query_one("#timer-box", Static)
        time_str = self.client.timer.get_time_string()
        state = self.client.timer.state
        timer_box.update(f"{time_str} [{state}]")

        if self.client.room_code:
            self.sub_title = (
                f"User: {self.client.nickname} | Room: {self.client.room_code}"
            )
        else:
            self.sub_title = f"User: {self.client.nickname}"

    def action_focus_input(self) -> None:
        """Jumps cursor straight to the command input bar."""
        self.query_one("#command-input", Input).focus()

    def action_start_timer(self) -> None:
        if self.client.timer.state != "FOCUS":
            planned_mins = int(self.client.timer.focus_duration // 60)
            self.current_session_id = self.db.save_new_session(
                self.client.nickname, planned_mins
            )
            self.log_event(
                f"[green]Database session #{self.current_session_id} started ({planned_mins}m).[/green]"
            )

            self.client.timer.start()
            self.monitor.start(self.current_session_id)
        self.update_timer_ui()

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
            self.log_event(
                "  [green]/start[/]               - Start local focus session (saves to DB)"
            )
            self.log_event("  [green]/task <desc>[/]         - Add a task to your list")
            self.log_event(
                "  [green]/done <num>[/]          - Toggle task #num as done/undone"
            )
            self.log_event(
                "  [green]/clear[/]               - Remove all completed tasks"
            )
            self.log_event(
                "  [green]/stats[/]               - Show focus and task analytics"
            )
            self.log_event("  [green]/name <name>[/]         - Change your nickname")
            self.log_event(
                "  [green]/connect <uri>[/]       - Connect to relay server (ws:// or wss://)"
            )
            self.log_event(
                "  [green]/create <mins> <sec>[/] - Create a multiplayer study room"
            )
            self.log_event(
                "  [green]/join <code>[/]         - Join an existing 4-character room"
            )
            self.log_event("  [green]/help[/]                - Show this help menu")
            self.log_event("  [green]/quit[/]                - Exit application")

        elif command == "/start":
            self.action_start_timer()

        elif command == "/task":
            if args:
                title = args.strip()
                task_id = self.task_manager.add_task(title)
                task_list = self.query_one("#task-list", ListView)
                task_list.append(TaskListItem(title, done=False, task_id=task_id))
                self.log_event(f"Added task: [bold]{title}[/bold]")
            else:
                self.log_event("[red]Usage: /task <description>[/red]")

        elif command == "/done":
            task_list = self.query_one("#task-list", ListView)
            items = [
                item for item in task_list.children if isinstance(item, TaskListItem)
            ]
            try:
                idx = int(args.strip())
                if 1 <= idx <= len(items):
                    target = items[idx - 1]
                    target.toggle()

                    if target.task_id is not None:
                        self.task_manager.toggle_task_status(target.task_id)

                    status = "done" if target.done else "not done"
                    self.log_event(
                        f"[green]Marked task #{idx} as {status}:[/] {target.task_text}"
                    )
                else:
                    self.log_event(
                        f"[red]Task #{idx} out of range (1-{len(items)}).[/red]"
                    )
            except ValueError:
                self.log_event("[red]Usage: /done <task_number>[/red]")

        elif command == "/clear":
            task_list = self.query_one("#task-list", ListView)
            done_items = [
                item
                for item in task_list.children
                if isinstance(item, TaskListItem) and item.done
            ]
            if not done_items:
                self.log_event("[yellow]No completed tasks to clear.[/yellow]")
            else:
                for item in done_items:
                    item.remove()
                self.task_manager.clear_completed_tasks()
                self.log_event(
                    f"[green]Cleared {len(done_items)} completed task(s).[/green]"
                )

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

        elif command == "/name":
            if args:
                name = args.strip()
                self.client.nickname = name
                self.sub_title = self.client.nickname
                self.log_event(f"[green]Nickname changed to {name}[/green]")
            else:
                self.log_event("[red]Usage: /name <name>[/red]")

        elif command == "/connect":
            if args:
                self.log_event(f"[cyan]Connecting to relay server at {args}...[/cyan]")
                uri = args.strip()
                action_payload = {
                    "action": "CONNECT",
                    "nickname": self.client.nickname,
                }
                await self.client.connect(uri, action_payload)
            else:
                self.log_event("[red]Usage: /connect <ws:// or wss://uri>[/red]")

        elif command == "/create":
            durations = args.split()
            focus_m = int(durations[0]) if durations else 25
            penalty_s = int(durations[1]) if len(durations) > 1 else 30

            await self.client.create_room(focus_m, penalty_s)
            # TODO - update timer

        elif command == "/join":
            if args:
                await self.client.join_room(args)
            else:
                self.log_event("[red]Usage: /join <ROOM_CODE>[/red]")

        elif command == "/quit":
            await self.monitor.stop()
            if self.current_session_id:
                self.db.complete_session(self.current_session_id)
            self.exit()

        else:
            self.log_event(
                f"[red]Unknown command:[/red] {command}. Type [bold]/help[/bold] for options."
            )


if __name__ == "__main__":
    db = DatabaseManager()
    client = StudyRoomClient(nickname="Anonymous")
    app = FocusSentinelTUI(client, db)
    app.run()
