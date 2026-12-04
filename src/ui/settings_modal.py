from typing import ClassVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static

from core.settings import SettingsManager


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
                yield Label("Default Break Length (minutes):", classes="settings-label")
                yield Input(
                    value=str(self.settings.default_break_minutes),
                    placeholder="5",
                    id="settings-break-mins",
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
        break_raw = self.query_one("#settings-break-mins", Input).value.strip()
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
            break_mins = int(break_raw)
            if break_mins < 1:
                raise ValueError
        except ValueError:
            error_label.update("[red]Break length must be a whole number >= 1.[/red]")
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
                "default_break_minutes": break_mins,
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
