from textual.app import ComposeResult
from textual.widgets import ListItem, Static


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
