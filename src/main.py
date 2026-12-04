from core.cleaner import clear_test_gallery
from core.database import DatabaseManager
from core.settings import SettingsManager
from core.structure import initialize_directories
from remote.client import StudyRoomClient
from ui.tui import FocusSentinelTUI


def main() -> None:
    initialize_directories()
    clear_test_gallery()

    db = DatabaseManager()
    settings = SettingsManager()
    client = StudyRoomClient(nickname=settings.nickname)
    client.sync_settings(
        settings.default_focus_minutes,
        settings.default_penalty_seconds,
    )

    app = FocusSentinelTUI(client=client, db=db, settings=settings)
    app.run()


if __name__ == "__main__":
    main()
