import os

from core.database import DatabaseManager
from core.task_manager import TaskManager


def test_task_manager():
    # Use a separate test database
    db = DatabaseManager(db_name="test_tasks.db")
    manager = TaskManager(db)

    # Test adding tasks
    id1 = manager.add_task("Finish DPP task manager", "Implement SQLite CRUD", 3)
    id2 = manager.add_task("Study for OS", estimated_pomodoros=2)

    all_tasks = manager.get_all_tasks()
    assert len(all_tasks) == 2
    assert all_tasks[0]["title"] == "Finish DPP task manager"
    assert all_tasks[0]["status"] == "PENDING"
    assert all_tasks[1]["estimated_pomodoros"] == 2

    # Test toggling task status (PENDING <-> COMPLETED)
    status1 = manager.toggle_task_status(id1)
    assert status1 == "COMPLETED"

    status2 = manager.toggle_task_status(id1)
    assert status2 == "PENDING"

    manager.toggle_task_status(id1)
    completed_tasks = manager.get_all_tasks(status="COMPLETED")
    assert len(completed_tasks) == 1
    assert completed_tasks[0]["id"] == id1

    # Test updating a task
    updated = manager.update_task(id2, title="Study for OS exam", estimated_pomodoros=4)
    assert updated is True

    task2 = manager.get_task_by_id(id2)
    assert task2["title"] == "Study for OS exam"
    assert task2["estimated_pomodoros"] == 4

    # Test input validation
    try:
        manager.add_task("   ")
        assert False, "Should have raised ValueError for empty title"
    except ValueError:
        pass

    # Test deleting a single task and clearing completed tasks
    assert manager.delete_task(id2) is True
    assert manager.delete_task(9999) is False

    cleared_count = manager.clear_completed_tasks()
    assert cleared_count == 1
    assert len(manager.get_all_tasks()) == 0

    # Clean up the temporary test database file
    if os.path.exists(db.db_path):
        os.remove(db.db_path)

    print("All TaskManager tests passed!")


if __name__ == "__main__":
    test_task_manager()
