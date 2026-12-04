from core.database import DatabaseManager


# Manages CRUD operations for study tasks in the SQLite database
class TaskManager:
    def __init__(self, db=None):
        if db is None:
            self.db = DatabaseManager()
        else:
            self.db = db

    def add_task(self, title, description="", estimated_pomodoros=1):
        clean_title = title.strip()
        if clean_title == "":
            raise ValueError("Task title cannot be empty")

        if estimated_pomodoros < 1:
            raise ValueError("Estimated pomodoros must be at least 1.")

        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO tasks (title, description, status, estimated_pomodoros)
            VALUES (?, ?, ?, ?)
            """,
            (clean_title, description.strip(), "PENDING", estimated_pomodoros),
        )

        new_task_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return new_task_id

    def get_all_tasks(self, status=None):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        if status is not None:
            cursor.execute(
                """
                SELECT id, title, description, status, estimated_pomodoros, creation_date
                FROM tasks
                WHERE status = ?
                ORDER BY id ASC
                """,
                (status,),
            )
        else:
            cursor.execute(
                """
                SELECT id, title, description, status, estimated_pomodoros, creation_date
                FROM tasks
                ORDER BY id ASC
                """
            )

        rows = cursor.fetchall()
        conn.close()

        # Convert database rows into simple dictionaries
        tasks = []
        for row in rows:
            task = {
                "id": row[0],
                "title": row[1],
                "description": row[2],
                "status": row[3],
                "estimated_pomodoros": row[4],
                "creation_date": row[5],
            }
            tasks.append(task)

        return tasks

    def get_task_by_id(self, task_id):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, title, description, status, estimated_pomodoros, creation_date
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        )

        row = cursor.fetchone()
        conn.close()

        if row is None:
            return None

        return {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "status": row[3],
            "estimated_pomodoros": row[4],
            "creation_date": row[5],
        }

    def toggle_task_status(self, task_id):
        task = self.get_task_by_id(task_id)
        if task is None:
            return None

        if task["status"] == "COMPLETED":
            new_status = "PENDING"
        else:
            new_status = "COMPLETED"

        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE tasks
            SET status = ?
            WHERE id = ?
            """,
            (new_status, task_id),
        )

        conn.commit()
        conn.close()

        return new_status

    def update_task(
        self, task_id, title=None, description=None, estimated_pomodoros=None
    ):
        task = self.get_task_by_id(task_id)
        if task is None:
            return False

        new_title = task["title"]
        if title is not None:
            clean_title = title.strip()
            if clean_title == "":
                raise ValueError("Task title cannot be empty")
            new_title = clean_title

        new_description = task["description"]
        if description is not None:
            new_description = description.strip()

        new_pomodoros = task["estimated_pomodoros"]
        if estimated_pomodoros is not None:
            if estimated_pomodoros < 1:
                raise ValueError("Estimated pomodoros must be at least 1")
            new_pomodoros = estimated_pomodoros

        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, estimated_pomodoros = ?
            WHERE id = ?
            """,
            (new_title, new_description, new_pomodoros, task_id),
        )

        conn.commit()
        conn.close()

        return True

    def delete_task(self, task_id):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()

        return deleted

    def clear_completed_tasks(self):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM tasks WHERE status = ?", ("COMPLETED",))

        deleted_count = cursor.rowcount
        conn.commit()
        conn.close()

        return deleted_count
