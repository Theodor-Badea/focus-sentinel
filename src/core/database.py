import os
import sqlite3

from core.structure import DATA_DIR, resolve_shame_path


# Manages the SQLite database for storing focus sessions and distractions
class DatabaseManager:
    def __init__(self, db_name="focus_sentinel.db"):
        self.folder_name = str(DATA_DIR)
        self.db_path = f"{self.folder_name}/{db_name}"

        # Create the data folder if it doesn't exist yet
        if not os.path.exists(self.folder_name):
            os.makedirs(self.folder_name)

        self.create_tables()

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    def create_tables(self):
        conn = self.get_connection()
        cursor = conn.cursor()

        # Table for storing user study tasks
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'PENDING',
            estimated_pomodoros INTEGER DEFAULT 1,
            creation_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Table for tracking user focus sessions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nickname TEXT,
                planned_minutes INTEGER,
                status TEXT
            )
        """)

        # Table for the Wall of Shame, linked to the active session
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS distractions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                camera_image_path TEXT,
                desktop_screenshot_path TEXT
            )
        """)

        conn.commit()
        conn.close()

    def save_new_session(self, nickname, planned_minutes):
        conn = self.get_connection()
        cursor = conn.cursor()

        # Insert the new session and set its status to IN_PROGRESS
        cursor.execute(
            """
            INSERT INTO sessions (nickname, planned_minutes, status)
            VALUES (?, ?, ?)
        """,
            (nickname, planned_minutes, "IN_PROGRESS"),
        )

        # Retrieve the ID
        new_session_id = cursor.lastrowid

        conn.commit()
        conn.close()

        return new_session_id

    def save_distraction(self, session_id, camera_image_path, desktop_screenshot_path):
        conn = self.get_connection()
        cursor = conn.cursor()

        # Save the image paths and link them to the specific session ID
        cursor.execute(
            """
            INSERT INTO distractions (session_id, camera_image_path, desktop_screenshot_path)
            VALUES (?, ?, ?)
        """,
            (session_id, camera_image_path, desktop_screenshot_path),
        )

        conn.commit()
        conn.close()

    def update_session_status(self, session_id, status):
        conn = self.get_connection()
        cursor = conn.cursor()

        # Update the session status to the given value
        cursor.execute(
            """
            UPDATE sessions
            SET status = ?
            WHERE id = ?
        """,
            (status, session_id),
        )

        conn.commit()
        conn.close()

    def complete_session(self, session_id):
        # Update the session status to COMPLETED
        self.update_session_status(session_id, "COMPLETED")

    def stop_session(self, session_id):
        # Mark an early stopped session as STOPPED instead of COMPLETED
        self.update_session_status(session_id, "STOPPED")

    def get_distractions(self, session_id=None):
        conn = self.get_connection()
        cursor = conn.cursor()

        query = """
            SELECT
                d.id,
                d.session_id,
                COALESCE(s.nickname, 'Unknown') AS nickname,
                COALESCE(s.planned_minutes, 0) AS planned_minutes,
                COALESCE(s.status, 'UNKNOWN') AS session_status,
                d.camera_image_path,
                d.desktop_screenshot_path
            FROM distractions d
            LEFT JOIN sessions s ON d.session_id = s.id
        """
        params = ()
        if session_id is not None:
            query += " WHERE d.session_id = ?"
            params = (session_id,)
        query += " ORDER BY d.id DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        distractions = []
        for row in rows:
            cam_path = resolve_shame_path(row[5])
            screen_path = resolve_shame_path(row[6])
            distractions.append(
                {
                    "id": row[0],
                    "session_id": row[1],
                    "nickname": row[2],
                    "planned_minutes": row[3],
                    "session_status": row[4],
                    "camera_image_path": str(cam_path) if cam_path else "",
                    "desktop_screenshot_path": str(screen_path) if screen_path else "",
                    "camera_exists": bool(cam_path and cam_path.is_file()),
                    "desktop_exists": bool(screen_path and screen_path.is_file()),
                }
            )
        return distractions

    def delete_distraction(self, distraction_id):
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT camera_image_path, desktop_screenshot_path
            FROM distractions
            WHERE id = ?
            """,
            (distraction_id,),
        )
        row = cursor.fetchone()
        if row is None:
            conn.close()
            return None

        cursor.execute("DELETE FROM distractions WHERE id = ?", (distraction_id,))
        conn.commit()
        conn.close()

        cam_path = resolve_shame_path(row[0])
        screen_path = resolve_shame_path(row[1])
        return {
            "camera_image_path": str(cam_path) if cam_path else "",
            "desktop_screenshot_path": str(screen_path) if screen_path else "",
        }
