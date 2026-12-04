import json
from pathlib import Path

from core.structure import PROJECT_ROOT

DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "data" / "settings.json"

DEFAULT_SETTINGS = {
    "nickname": "Anonymous",
    "default_focus_minutes": 25,
    "default_break_minutes": 5,
    "default_penalty_seconds": 30,
    "theme": "sentinel-dark",
    "completed_sessions": 0,
}


class SettingsManager:
    def __init__(self, settings_path: Path | str | None = None):
        self.settings_path = Path(settings_path) if settings_path else DEFAULT_SETTINGS_PATH
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> dict:
        if not self.settings_path.exists():
            self._data = dict(DEFAULT_SETTINGS)
            self.save()
            return dict(self._data)

        try:
            loaded = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = {}

        merged = dict(DEFAULT_SETTINGS)
        if isinstance(loaded, dict):
            for key in DEFAULT_SETTINGS:
                if key in loaded:
                    merged[key] = loaded[key]

        self._data = self._sanitize(merged)
        return dict(self._data)

    def _sanitize(self, data: dict) -> dict:
        nickname = str(data.get("nickname", "")).strip() or DEFAULT_SETTINGS["nickname"]

        try:
            focus_minutes = max(1, int(data.get("default_focus_minutes", 25)))
        except (TypeError, ValueError):
            focus_minutes = DEFAULT_SETTINGS["default_focus_minutes"]

        try:
            break_minutes = max(1, int(data.get("default_break_minutes", 5)))
        except (TypeError, ValueError):
            break_minutes = DEFAULT_SETTINGS["default_break_minutes"]

        try:
            penalty_seconds = max(0, int(data.get("default_penalty_seconds", 30)))
        except (TypeError, ValueError):
            penalty_seconds = DEFAULT_SETTINGS["default_penalty_seconds"]

        theme = data.get("theme", DEFAULT_SETTINGS["theme"])
        if theme not in ("sentinel-dark", "sentinel-light"):
            theme = DEFAULT_SETTINGS["theme"]

        try:
            completed_sessions = max(0, int(data.get("completed_sessions", 0)))
        except (TypeError, ValueError):
            completed_sessions = 0

        return {
            "nickname": nickname,
            "default_focus_minutes": focus_minutes,
            "default_break_minutes": break_minutes,
            "default_penalty_seconds": penalty_seconds,
            "theme": theme,
            "completed_sessions": completed_sessions,
        }

    def save(self) -> None:
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(
            json.dumps(self._data, indent=2) + "\n",
            encoding="utf-8",
        )

    @property
    def nickname(self) -> str:
        return self._data["nickname"]

    @property
    def default_focus_minutes(self) -> int:
        return self._data["default_focus_minutes"]

    @property
    def default_break_minutes(self) -> int:
        return self._data["default_break_minutes"]

    @property
    def default_penalty_seconds(self) -> int:
        return self._data["default_penalty_seconds"]

    @property
    def theme(self) -> str:
        return self._data["theme"]

    @property
    def completed_sessions(self) -> int:
        return self._data["completed_sessions"]

    def update(
        self,
        *,
        nickname: str | None = None,
        default_focus_minutes: int | None = None,
        default_break_minutes: int | None = None,
        default_penalty_seconds: int | None = None,
        theme: str | None = None,
    ) -> dict:
        updated = dict(self._data)
        if nickname is not None:
            updated["nickname"] = nickname
        if default_focus_minutes is not None:
            updated["default_focus_minutes"] = default_focus_minutes
        if default_break_minutes is not None:
            updated["default_break_minutes"] = default_break_minutes
        if default_penalty_seconds is not None:
            updated["default_penalty_seconds"] = default_penalty_seconds
        if theme is not None:
            updated["theme"] = theme

        self._data = self._sanitize(updated)
        self.save()
        return dict(self._data)

    def increment_completed_sessions(self) -> int:
        self._data["completed_sessions"] += 1
        self.save()
        return self._data["completed_sessions"]
