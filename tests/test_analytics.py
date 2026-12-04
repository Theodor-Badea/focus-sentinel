import os

from core.analytics import FocusAnalytics
from core.database import DatabaseManager


def test_empty_database():
    test_db_name = "test_empty_analytics.db"
    db = DatabaseManager(db_name=test_db_name)
    analytics = FocusAnalytics(db)

    report = analytics.get_summary_report("Anonymous")

    assert report["total_sessions"] == 0
    assert report["completed_sessions"] == 0
    assert report["total_planned_minutes"] == 0
    assert report["total_distractions"] == 0
    assert report["clean_sessions"] == 0
    assert report["avg_distractions_per_session"] == 0.0
    assert report["total_tasks"] == 0
    assert report["completed_tasks"] == 0
    assert report["pending_tasks"] == 0
    assert report["completion_rate"] == 0.0
    assert report["focus_score"] == 100.0

    # Remove the temporary test database file
    if os.path.exists(db.db_path):
        os.remove(db.db_path)

    print("test_empty_database passed!")


def test_analytics_with_data():
    test_db_name = "test_data_analytics.db"
    db = DatabaseManager(db_name=test_db_name)
    analytics = FocusAnalytics(db)

    # Create two completed sessions for user "Ionel"
    session_1 = db.save_new_session("Ionel", 25)
    db.complete_session(session_1)  # Clean session with 0 distractions

    session_2 = db.save_new_session("Ionel", 50)
    db.save_distraction(session_2, "cam1.jpg", "desk1.jpg")
    db.save_distraction(session_2, "cam2.jpg", "desk2.jpg")
    db.complete_session(session_2)  # Session with 2 distractions

    # Add one session for another user to test nickname filtering
    other_session = db.save_new_session("Georgel", 25)
    db.complete_session(other_session)

    # Insert sample tasks into the database
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO tasks (title, status, estimated_pomodoros) VALUES (?, ?, ?)",
        ("Study OOP", "COMPLETED", 2),
    )
    cursor.execute(
        "INSERT INTO tasks (title, status, estimated_pomodoros) VALUES (?, ?, ?)",
        ("Write unit tests", "PENDING", 1),
    )
    conn.commit()
    conn.close()

    # Check the generated report for "Ionel"
    report = analytics.get_summary_report("Ionel")

    assert report["total_sessions"] == 2
    assert report["completed_sessions"] == 2
    assert report["total_planned_minutes"] == 75
    assert report["total_distractions"] == 2
    assert report["clean_sessions"] == 1
    assert report["avg_distractions_per_session"] == 1.0
    assert report["focus_score"] == 50.0

    assert report["total_tasks"] == 2
    assert report["completed_tasks"] == 1
    assert report["pending_tasks"] == 1
    assert report["total_estimated_pomodoros"] == 3
    assert report["completion_rate"] == 50.0

    # Remove the temporary test database file
    if os.path.exists(db.db_path):
        os.remove(db.db_path)

    print("test_analytics_with_data passed!")


if __name__ == "__main__":
    test_empty_database()
    test_analytics_with_data()
    print("All analytics tests passed successfully!")
