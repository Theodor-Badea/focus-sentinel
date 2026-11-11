import sys
from pathlib import Path
import time

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from core.pomodoro import PomodoroTimer


def test_pomodoro_flow():
    print("=== RUNNING POMODORO TIMER TESTS ===")

    timer = PomodoroTimer(focus_minutes=1, penalty_seconds=10)
    assert timer.state == "IDLE", f"Assertion failed: initial state is {timer.state}, expected IDLE"
    print("[PASS] 1. Initial state verified as IDLE")

    timer.start()
    assert timer.state == "FOCUS", f"Assertion failed: state is {timer.state}, expected FOCUS"
    assert timer.get_time_string() == "01:00", f"Assertion failed: time is {timer.get_time_string()}, expected 01:00"
    print(f"[PASS] 2. Timer started successfully. Current time: {timer.get_time_string()}")

    time.sleep(2)
    timer.update_time()
    print(f"[PASS] 3. Time elapsed recorded. Remaining time: {timer.get_time_string()}")
    assert timer.remaining_seconds < 60, "Assertion failed: remaining time did not decrease"

    print("\n--- Simulating distraction detection ---")
    timer.pause_for_distraction(wall_path="fake/path/shame.png", screen_path="fake/path/screen.png")

    assert timer.state == "PAUSED", f"Assertion failed: state is {timer.state}, expected PAUSED"
    assert len(timer.distractions) == 1, "Assertion failed: incident counter did not increment"
    print(f"[PASS] 4. Distraction recorded. Total logged incidents: {len(timer.distractions)}")
    print(f"       Remaining time with applied penalty: {timer.get_time_string()}")

    print("\n--- Simulating return to focus ---")
    timer.resume()
    assert timer.state == "FOCUS", f"Assertion failed: state is {timer.state}, expected FOCUS"
    print(f"[PASS] 5. Session resumed. Active state: {timer.state}")

    print("\nAll unit tests passed successfully.")


if __name__ == "__main__":
    test_pomodoro_flow()