from pathlib import Path
from typing import ClassVar

from PIL import Image
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, ListView, Static

from core.cleaner import delete_images
from core.database import DatabaseManager
from core.structure import SHAME_GALLERY_PATH
from ui.shame_list_item import ShameListItem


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


class WallOfShameModal(ModalScreen[None]):
    BINDINGS: ClassVar = [
        ("escape", "close", "Close"),
        ("v", "toggle_view", "Cam/Desktop"),
    ]

    def __init__(self, db: DatabaseManager, gallery_path: Path | None = None):
        super().__init__()
        self.db = db
        self.gallery_path = gallery_path or SHAME_GALLERY_PATH
        self.records: list[dict] = []
        self.view_mode = "camera"

    def compose(self) -> ComposeResult:
        with Vertical(id="shame-dialog") as dialog:
            dialog.border_title = "Wall of Shame Gallery"
            dialog.border_subtitle = str(self.gallery_path)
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
        dialog.border_subtitle = f"{len(self.records)} captures · {self.gallery_path}"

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
            f"Directory: [bold]{self.gallery_path}[/bold]\n"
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
            f"Folder: [dim]{self.gallery_path}[/dim]"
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
