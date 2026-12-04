from textual.widgets import ListView

from ui.task_list_item import TaskListItem


class CommandHandler:
    def __init__(self, app):
        self.app = app

    async def execute(self, raw_command: str) -> None:
        cmd = raw_command.strip()
        if not cmd:
            return

        parts = cmd.split(maxsplit=1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        if command == "/help":
            self._show_help()
        elif command == "/start":
            self.app.action_start_timer()
        elif command == "/pause":
            self._handle_pause()
        elif command == "/resume":
            self._handle_resume()
        elif command == "/break":
            await self._handle_break(args)
        elif command in ("/stop", "/reset"):
            await self._handle_stop()
        elif command == "/task":
            self._handle_add_task(args)
        elif command == "/tasks":
            await self._handle_list_tasks(args)
        elif command == "/done":
            self._handle_done(args)
        elif command in ("/remove", "/delete"):
            await self._handle_remove(command, args)
        elif command == "/clear":
            await self._handle_clear()
        elif command == "/stats":
            self._handle_stats(args)
        elif command in ("/shame", "/wall"):
            self.app.action_open_shame_wall()
        elif command == "/name":
            await self._handle_name(args)
        elif command == "/settings":
            self.app.action_open_settings()
        elif command == "/theme":
            self._handle_theme(args)
        elif command == "/connect":
            await self._handle_connect(args)
        elif command == "/disconnect":
            await self._handle_disconnect()
        elif command == "/create":
            await self._handle_create(args)
        elif command == "/join":
            await self._handle_join(args)
        elif command == "/quit":
            await self._handle_quit()
        else:
            self.app.log_event(
                f"[red]Unknown command:[/red] {command}. Type [bold]/help[/bold] for options."
            )

    def _show_help(self) -> None:
        self.app.log_event("[bold cyan]--- Available Commands ---[/]")
        self.app.log_event("  [green]/start[/]               - Start or resume focus session")
        self.app.log_event("  [green]/pause[/]               - Pause active focus timer")
        self.app.log_event("  [green]/resume[/]              - Resume paused focus timer")
        self.app.log_event("  [green]/break \\[mins][/]        - Start a break timer")
        self.app.log_event("  [green]/stop[/]                - Stop and reset focus timer")
        self.app.log_event("  [green]/task <desc>[/]         - Add a task to your list")
        self.app.log_event("  [green]/tasks \\[status][/]      - List tasks (all, pending, or completed)")
        self.app.log_event("  [green]/done <name>[/]         - Toggle a task as done/undone by name")
        self.app.log_event("  [green]/remove <name>[/]       - Remove a task by name")
        self.app.log_event("  [green]/clear[/]               - Remove all completed tasks")
        self.app.log_event("  [green]/stats \\[all][/]         - Show focus and task analytics")
        self.app.log_event("  [green]/shame[/]               - Open Wall of Shame gallery")
        self.app.log_event("  [green]/name <name>[/]         - Change your nickname")
        self.app.log_event("  [green]/settings[/]            - Open mini menu for default settings & stats")
        self.app.log_event("  [green]/theme \\[light|dark][/]  - Switch or toggle Light/Dark mode")
        self.app.log_event("  [green]/connect \\[uri][/]       - Connect to relay server (default ws://localhost:8765)")
        self.app.log_event("  [green]/disconnect[/]          - Disconnect from relay server")
        self.app.log_event("  [green]/create \\[m] \\[s] \\[b][/]   - Create a multiplayer study room")
        self.app.log_event("  [green]/join <code>[/]         - Join an existing 4-character room")
        self.app.log_event("  [green]/help[/]                - Show this help menu")
        self.app.log_event("  [green]/quit[/]                - Exit application")

    def _handle_pause(self) -> None:
        if self.app.client.timer.state == "FOCUS":
            self.app.client.timer.pause()
            self.app.update_timer_ui()
        else:
            self.app.log_event("[yellow]Timer is not running in FOCUS mode.[/yellow]")

    def _handle_resume(self) -> None:
        if self.app.client.timer.state == "PAUSED":
            self.app.client.timer.resume(manual=True)
            self.app.update_timer_ui()
        else:
            self.app.log_event("[yellow]Timer is not paused.[/yellow]")

    async def _handle_break(self, args: str) -> None:
        break_mins = None
        if args.strip():
            try:
                break_mins = int(args.strip())
                if break_mins < 1:
                    raise ValueError
            except ValueError:
                self.app.log_event("[red]Usage: /break \\[minutes][/red]")
                return
        await self.app.action_start_break(break_minutes=break_mins)

    async def _handle_stop(self) -> None:
        if self.app.client.timer.state != "IDLE" or self.app.current_session_id is not None:
            await self.app.action_stop_timer()
        else:
            self.app.client.timer.stop()
            self.app.update_timer_ui()

    def _handle_add_task(self, args: str) -> None:
        title = args.strip()
        if not title:
            self.app.log_event("[red]Usage: /task <description>[/red]")
            return
        try:
            task_id = self.app.task_manager.add_task(title)
        except ValueError as e:
            self.app.log_event(f"[red]{e}[/red]")
            return
        task_list = self.app.query_one("#task-list", ListView)
        task_list.append(TaskListItem(title, done=False, task_id=task_id))
        self.app.log_event(f"Added task: [bold]{title}[/bold]")

    async def _handle_list_tasks(self, args: str) -> None:
        status_arg = args.strip().upper()
        if status_arg in ("", "ALL"):
            status_filter = None
            header = "All Tasks"
            await self.app.sync_task_list_from_db()
        elif status_arg in ("PENDING", "COMPLETED"):
            status_filter = status_arg
            header = f"{status_arg.title()} Tasks"
        else:
            self.app.log_event("[red]Usage: /tasks \\[pending|completed][/red]")
            return

        tasks = self.app.task_manager.get_all_tasks(status=status_filter)
        self.app.log_event(f"[bold cyan]--- {header} ({len(tasks)}) ---[/]")
        if not tasks:
            self.app.log_event("  [dim]No tasks found.[/dim]")
        else:
            for task in tasks:
                mark = "✓" if task["status"] == "COMPLETED" else "○"
                self.app.log_event(f"  {mark} [bold]{task['title']}[/bold] [dim](#{task['id']})[/dim]")

    def _handle_done(self, args: str) -> None:
        if not args.strip():
            self.app.log_event("[red]Usage: /done <task_name>[/red]")
            return
        target = self.app.find_task_by_name(args)
        if target:
            self.app.toggle_task_item(target)

    async def _handle_remove(self, command: str, args: str) -> None:
        if not args.strip():
            self.app.log_event(f"[red]Usage: {command} <task_name>[/red]")
            return
        target = self.app.find_task_by_name(args)
        if target:
            task_name = target.task_text
            if target.task_id is not None:
                self.app.task_manager.delete_task(target.task_id)
            await target.remove()
            self.app.log_event(f"[green]Removed task:[/] {task_name}")

    async def _handle_clear(self) -> None:
        task_list = self.app.query_one("#task-list", ListView)
        done_items = [
            item for item in task_list.children
            if isinstance(item, TaskListItem) and item.done
        ]
        if not done_items:
            self.app.log_event("[yellow]No completed tasks to clear.[/yellow]")
            return
        for item in done_items:
            await item.remove()
        self.app.task_manager.clear_completed_tasks()
        self.app.log_event(f"[green]Cleared {len(done_items)} completed task(s).[/green]")

    def _handle_stats(self, args: str) -> None:
        show_all = args.strip().lower() == "all"
        target_nick = None if show_all else self.app.client.nickname
        title = "All Users" if show_all else self.app.client.nickname
        report = self.app.analytics.get_summary_report(target_nick)
        self.app.log_event(f"[bold cyan]--- Focus Analytics ({title}) ---[/]")
        self.app.log_event(
            f"  Sessions: [bold]{report['completed_sessions']}/{report['total_sessions']}[/] completed "
            f"([green]{report['total_planned_minutes']} min[/])"
        )
        self.app.log_event(
            f"  Clean sessions: [bold]{report['clean_sessions']}[/] | "
            f"Distractions: [bold]{report['total_distractions']}[/] "
            f"(avg {report['avg_distractions_per_session']}/session)"
        )
        self.app.log_event(
            f"  Tasks: [bold]{report['completed_tasks']}/{report['total_tasks']}[/] completed "
            f"([green]{report['completion_rate']}%[/]) | "
            f"Est. Pomodoros: [bold]{report['total_estimated_pomodoros']}[/]"
        )
        self.app.log_event(f"  Focus Score: [bold green]{report['focus_score']}%[/]")

    async def _handle_name(self, args: str) -> None:
        if not args.strip():
            self.app.log_event("[red]Usage: /name <name>[/red]")
            return
        name = args.strip()
        self.app.client.set_local_nickname(name)
        self.app.settings.update(nickname=name)
        if self.app.client.websocket:
            await self.app.client.send_nickname_update()
        self.app.refresh_room_panel()
        self.app.log_event(f"[green]Nickname changed to {name}[/green]")

    def _handle_theme(self, args: str) -> None:
        choice = args.strip().lower()
        if choice in ("", "toggle"):
            self.app.action_toggle_theme()
        elif choice == "light":
            self.app.theme = "sentinel-light"
            self.app.settings.update(theme="sentinel-light")
            self.app.update_subtitle()
            self.app.log_event("[cyan]Switched to Light mode.[/cyan]")
        elif choice == "dark":
            self.app.theme = "sentinel-dark"
            self.app.settings.update(theme="sentinel-dark")
            self.app.update_subtitle()
            self.app.log_event("[cyan]Switched to Dark mode.[/cyan]")
        else:
            self.app.log_event("[red]Usage: /theme \\[light|dark][/red]")

    async def _handle_connect(self, args: str) -> None:
        uri = args.strip() or "ws://localhost:8765"
        self.app.log_event(f"[cyan]Connecting to relay server at {uri}...[/cyan]")
        action_payload = {
            "action": "CONNECT",
            "nickname": self.app.client.nickname,
        }
        await self.app.client.connect(uri, action_payload)
        self.app.refresh_room_panel()

    async def _handle_disconnect(self) -> None:
        if self.app.client.websocket:
            await self.app.client.disconnect()
            self.app.refresh_room_panel()
            self.app.log_event("[yellow]Disconnected from relay server.[/yellow]")
        else:
            self.app.log_event("[yellow]Already offline.[/yellow]")

    async def _handle_create(self, args: str) -> None:
        durations = args.split()
        try:
            focus_m = int(durations[0]) if durations else self.app.settings.default_focus_minutes
            penalty_s = int(durations[1]) if len(durations) > 1 else self.app.settings.default_penalty_seconds
            break_m = int(durations[2]) if len(durations) > 2 else self.app.settings.default_break_minutes
        except ValueError:
            self.app.log_event("[red]Usage: /create \\[focus_minutes] \\[penalty_seconds] \\[break_minutes][/red]")
            return

        await self.app.client.create_room(focus_m, penalty_s, break_minutes=break_m)
        self.app.update_timer_ui()
        self.app.refresh_room_panel()

    async def _handle_join(self, args: str) -> None:
        if args.strip():
            await self.app.client.join_room(args)
        else:
            self.app.log_event("[red]Usage: /join <ROOM_CODE>[/red]")

    async def _handle_quit(self) -> None:
        await self.app.monitor.stop()
        await self.app.client.disconnect()
        if self.app.current_session_id is not None:
            if self.app.client.timer.state != "COMPLETED":
                self.app.db.stop_session(self.app.current_session_id)
            else:
                self.app.db.complete_session(self.app.current_session_id)
        self.app.exit()
