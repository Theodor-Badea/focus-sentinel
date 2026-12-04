import time


class PomodoroTimer:
    def __init__(self, focus_minutes=25, penalty_seconds=30, break_minutes=5):
        self.focus_duration = focus_minutes * 60
        self.break_duration = break_minutes * 60
        self.remaining_seconds = focus_minutes * 60
        self.penalty_seconds = penalty_seconds

        self.state = "IDLE"
        self.manual_paused = False

        self.total_focused_seconds = 0
        self.total_wasted_seconds = 0

        self.last_check_time = 0

        self.distractions = []
        self.log_callback = print

    def _log(self, message: str):
        if self.log_callback:
            self.log_callback(message)

    def start(self, remaining_seconds=None):
        # Start with full duration by default, or with custom time for mid-session join
        if remaining_seconds is None:
            self.remaining_seconds = self.focus_duration
        else:
            if remaining_seconds < 0:
                self.remaining_seconds = 0
            elif remaining_seconds > self.focus_duration:
                self.remaining_seconds = self.focus_duration
            else:
                self.remaining_seconds = remaining_seconds

        self.state = "FOCUS"
        self.manual_paused = False
        self.last_check_time = time.time()
        self._log("Pomodoro: The study session has started!")

    def start_break(self, remaining_seconds=None):
        # Start a break with full break duration, or with custom time for room sync
        if remaining_seconds is None:
            self.remaining_seconds = self.break_duration
        else:
            if remaining_seconds < 0:
                self.remaining_seconds = 0
            elif remaining_seconds > self.break_duration:
                self.remaining_seconds = self.break_duration
            else:
                self.remaining_seconds = remaining_seconds

        self.state = "BREAK"
        self.manual_paused = False
        self.last_check_time = time.time()
        self._log("Pomodoro: Break time has started!")

    def pause(self, manual: bool = True):
        if self.state == "FOCUS":
            self.update_time()
            self.state = "PAUSED"
            self.manual_paused = manual
            self._log("Pomodoro: Timer paused.")
        elif self.state == "PAUSED":
            self.manual_paused = manual

    def stop(self):
        # Save elapsed time before resetting the timer
        if self.state == "FOCUS" or self.state == "PAUSED" or self.state == "BREAK":
            self.update_time()

        # Reset timer back to IDLE state
        self.state = "IDLE"
        self.manual_paused = False
        self.remaining_seconds = self.focus_duration
        self.last_check_time = 0
        self._log("Pomodoro: The study session has been stopped and reset.")

    def update_time(self):
        if self.state == "IDLE" or self.state == "COMPLETED":
            return

        current_time = time.time()
        elapsed_seconds = current_time - self.last_check_time
        self.last_check_time = current_time

        if self.state == "FOCUS":
            self.remaining_seconds = self.remaining_seconds - elapsed_seconds
            self.total_focused_seconds = self.total_focused_seconds + elapsed_seconds

            if self.remaining_seconds <= 0:
                self.remaining_seconds = 0
                self.state = "COMPLETED"
                self._log("Pomodoro: Congrats! The session is over!")

        elif self.state == "PAUSED":
            self.total_wasted_seconds = self.total_wasted_seconds + elapsed_seconds

        elif self.state == "BREAK":
            self.remaining_seconds = self.remaining_seconds - elapsed_seconds

            if self.remaining_seconds <= 0:
                self.remaining_seconds = self.focus_duration
                self.state = "IDLE"
                self.last_check_time = 0
                self._log("Pomodoro: Break is over! Ready for a new focus session.")

    def pause_for_distraction(self, wall_path=None, screen_path=None):
        # Do not apply distraction penalties during a break or when idle
        if self.state != "FOCUS" and self.state != "PAUSED":
            return

        self.update_time()

        distraction_info = {
            "timestamp": time.time(),
            "wall_photo": wall_path,
            "screen_photo": screen_path,
            "penalty": self.penalty_seconds,
        }

        self.distractions.append(distraction_info)

        if self.state == "FOCUS":
            self.state = "PAUSED"
            self.manual_paused = False
            self.remaining_seconds = self.remaining_seconds + self.penalty_seconds

            self.remaining_seconds = min(self.remaining_seconds, self.focus_duration)

            self._log(
                f"Pomodoro: PAUSE! You have been given +{self.penalty_seconds}s penalization."
            )

    def resume(self, manual: bool = False):
        if self.state == "PAUSED" and (manual or not self.manual_paused):
            self.update_time()
            self.state = "FOCUS"
            was_manual = self.manual_paused
            self.manual_paused = False
            if was_manual:
                self._log("Pomodoro: The timer has resumed!")
            else:
                self._log(
                    "Pomodoro: You've put down your phone. The timer has resumed!"
                )

    def get_time_string(self):
        total_secs = int(self.remaining_seconds)
        minutes = total_secs // 60
        seconds = total_secs % 60
        return f"{minutes:02d}:{seconds:02d}"

    def sync_remaining(self, seconds: float):
        if self.state == "IDLE" or self.state == "COMPLETED":
            return

        current_time = time.time()
        if self.last_check_time > 0:
            elapsed_seconds = max(0.0, current_time - self.last_check_time)
            if self.state == "FOCUS":
                self.total_focused_seconds = (
                    self.total_focused_seconds + elapsed_seconds
                )
            elif self.state == "PAUSED":
                self.total_wasted_seconds = self.total_wasted_seconds + elapsed_seconds

        self.remaining_seconds = max(0.0, seconds)
        self.last_check_time = current_time

    def complete(self):
        if self.state == "COMPLETED":
            return

        if (
            self.state == "FOCUS" or self.state == "PAUSED"
        ) and self.last_check_time > 0:
            elapsed_seconds = max(0.0, time.time() - self.last_check_time)
            if self.state == "FOCUS":
                self.total_focused_seconds = (
                    self.total_focused_seconds + elapsed_seconds
                )
            elif self.state == "PAUSED":
                self.total_wasted_seconds = self.total_wasted_seconds + elapsed_seconds

        self.remaining_seconds = 0
        self.state = "COMPLETED"
        self.manual_paused = False
        self.last_check_time = 0
        self._log("Pomodoro: Congrats! The session is over!")
