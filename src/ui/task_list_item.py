from textual.app import ComposeResult
from textual.widgets import ListItem, Static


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
