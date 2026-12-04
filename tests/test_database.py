import os
import sqlite3

from core.database import DatabaseManager


def run_tests():

    # Create a temporary database just for testing
    db = DatabaseManager("test_db.db")

    # Check if the database file was actually created
    if os.path.exists(db.db_path):
        print("OK: Database file was created.")
    else:
        print("ERROR: Database file is missing.")

    # Add a fake session and get its ID
    session_id = db.save_new_session("Popescu", 25)

    # The first session should always have ID 1
    if session_id == 1:
        print("OK: Session saved with ID 1.")
    else:
        print("ERROR: Session ID is wrong.")

    # Add a fake distraction for our session
    db.save_distraction(session_id, "cam.png", "screen.png")

    # Open the database to see if the data is really inside
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()

    # Read the session we just inserted
    cursor.execute("SELECT nickname, planned_minutes FROM sessions WHERE id = 1")
    session_data = cursor.fetchone()

    # Check if the data matches what we put in
    if session_data == ("Popescu", 25):
        print("OK: Session data is correct.")
    else:
        print("ERROR: Session data is wrong.")

    # Read the distraction we just inserted
    cursor.execute(
        "SELECT camera_image_path, desktop_screenshot_path FROM distractions WHERE session_id = 1"
    )
    distraction_data = cursor.fetchone()

    # Check if the image paths match
    if distraction_data == ("cam.png", "screen.png"):
        print("OK: Distraction data is correct.")
    else:
        print("ERROR: Distraction data is wrong.")

    # Verify get_distractions returns the linked record with resolved paths
    distractions = db.get_distractions(session_id=session_id)
    assert len(distractions) == 1
    assert distractions[0]["nickname"] == "Popescu"
    assert distractions[0]["camera_image_path"].endswith("cam.png")
    assert distractions[0]["desktop_screenshot_path"].endswith("screen.png")
    print("OK: get_distractions returned expected record.")

    # Verify delete_distraction removes the record
    deleted = db.delete_distraction(distractions[0]["id"])
    assert deleted is not None
    assert db.get_distractions(session_id=session_id) == []
    print("OK: delete_distraction removed record.")

    # Stop the session early and check if status becomes STOPPED
    db.stop_session(session_id)
    cursor.execute("SELECT status FROM sessions WHERE id = 1")
    status_data = cursor.fetchone()

    if status_data == ("STOPPED",):
        print("OK: Session status updated to STOPPED.")
    else:
        print("ERROR: Session status is wrong.")

    conn.close()

    # Delete the test database
    os.remove(db.db_path)
    print("Done! Test database was deleted.")


if __name__ == "__main__":
    run_tests()
