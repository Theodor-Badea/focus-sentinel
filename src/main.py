from core.cleaner import clear_test_gallery
from core.database import DatabaseManager
from core.structure import initialize_directories
from remote.client import StudyRoomClient
from ui.tui import FocusSentinelTUI


def main() -> None:
    initialize_directories()
    clear_test_gallery()

    db = DatabaseManager()
    client = StudyRoomClient(nickname="Anonymous")

    app = FocusSentinelTUI(client=client, db=db)
    app.run()


if __name__ == "__main__":
    main()
