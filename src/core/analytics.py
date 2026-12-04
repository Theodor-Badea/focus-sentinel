from core.database import DatabaseManager


class FocusAnalytics:
    def __init__(self, db=None):
        if db is None:
            self.db = DatabaseManager()
        else:
            self.db = db

    def get_session_stats(self, nickname=None):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        if nickname is not None:
            cursor.execute(
                "SELECT status, planned_minutes FROM sessions WHERE nickname = ?",
                (nickname,),
            )
        else:
            cursor.execute("SELECT status, planned_minutes FROM sessions")

        rows = cursor.fetchall()
        conn.close()

        total_sessions = len(rows)
        completed_sessions = 0
        total_planned_minutes = 0

        for status, planned_minutes in rows:
            if status == "COMPLETED":
                completed_sessions = completed_sessions + 1
                if planned_minutes is not None:
                    total_planned_minutes = total_planned_minutes + planned_minutes

        return {
            "total_sessions": total_sessions,
            "completed_sessions": completed_sessions,
            "total_planned_minutes": total_planned_minutes,
        }

    def get_distraction_stats(self, nickname=None):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        # Fetch all sessions
        if nickname is not None:
            cursor.execute(
                "SELECT id, status FROM sessions WHERE nickname = ?",
                (nickname,),
            )
        else:
            cursor.execute("SELECT id, status FROM sessions")

        sessions = cursor.fetchall()

        total_sessions = len(sessions)
        total_distractions = 0
        clean_sessions = 0

        # For each session, count how many distractions exist in the distractions table
        for session_id, status in sessions:
            cursor.execute(
                "SELECT COUNT(*) FROM distractions WHERE session_id = ?",
                (session_id,),
            )
            row = cursor.fetchone()
            distractions_count = row[0]

            total_distractions = total_distractions + distractions_count

            if status == "COMPLETED" and distractions_count == 0:
                clean_sessions = clean_sessions + 1

        conn.close()

        if total_sessions > 0:
            avg_distractions = round(total_distractions / total_sessions, 2)
        else:
            avg_distractions = 0.0

        return {
            "total_distractions": total_distractions,
            "clean_sessions": clean_sessions,
            "avg_distractions_per_session": avg_distractions,
        }

    def get_task_stats(self):
        conn = self.db.get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT status, estimated_pomodoros FROM tasks")
        rows = cursor.fetchall()
        conn.close()

        total_tasks = len(rows)
        completed_tasks = 0
        total_estimated_pomodoros = 0

        for status, estimated_pomodoros in rows:
            if status == "COMPLETED":
                completed_tasks = completed_tasks + 1
            if estimated_pomodoros is not None:
                total_estimated_pomodoros = (
                    total_estimated_pomodoros + estimated_pomodoros
                )

        pending_tasks = total_tasks - completed_tasks

        if total_tasks > 0:
            completion_rate = round((completed_tasks / total_tasks) * 100, 1)
        else:
            completion_rate = 0.0

        return {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": pending_tasks,
            "total_estimated_pomodoros": total_estimated_pomodoros,
            "completion_rate": completion_rate,
        }

    def get_summary_report(self, nickname=None):
        session_stats = self.get_session_stats(nickname)
        distraction_stats = self.get_distraction_stats(nickname)
        task_stats = self.get_task_stats()

        completed = session_stats["completed_sessions"]
        clean = distraction_stats["clean_sessions"]

        if completed > 0:
            focus_score = round((clean / completed) * 100, 1)
        else:
            focus_score = 100.0

        report = {
            "total_sessions": session_stats["total_sessions"],
            "completed_sessions": session_stats["completed_sessions"],
            "total_planned_minutes": session_stats["total_planned_minutes"],
            "total_distractions": distraction_stats["total_distractions"],
            "clean_sessions": distraction_stats["clean_sessions"],
            "avg_distractions_per_session": distraction_stats[
                "avg_distractions_per_session"
            ],
            "total_tasks": task_stats["total_tasks"],
            "completed_tasks": task_stats["completed_tasks"],
            "pending_tasks": task_stats["pending_tasks"],
            "total_estimated_pomodoros": task_stats["total_estimated_pomodoros"],
            "completion_rate": task_stats["completion_rate"],
            "focus_score": focus_score,
        }

        return report
