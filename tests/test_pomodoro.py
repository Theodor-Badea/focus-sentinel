import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from core.pomodoro import PomodoroTimer


def test_pomodoro_flow():
    print("=== RUNNING POMODORO TIMER TESTS ===")

    timer = PomodoroTimer(focus_minutes=1, penalty_seconds=10)
    assert timer.state == "IDLE", (
        f"Assertion failed: initial state is {timer.state}, expected IDLE"
    )
    print("[PASS] 1. Initial state verified as IDLE")

    timer.start()
    assert timer.state == "FOCUS", (
        f"Assertion failed: state is {timer.state}, expected FOCUS"
    )
    assert timer.get_time_string() == "01:00", (
        f"Assertion failed: time is {timer.get_time_string()}, expected 01:00"
    )
    print(
        f"[PASS] 2. Timer started successfully. Current time: {timer.get_time_string()}"
    )

    time.sleep(2)
    timer.update_time()
    print(f"[PASS] 3. Time elapsed recorded. Remaining time: {timer.get_time_string()}")
    assert timer.remaining_seconds < 60, (
        "Assertion failed: remaining time did not decrease"
    )

    print("\n--- Simulating distraction detection ---")
    timer.pause_for_distraction(
        wall_path="fake/path/shame.png", screen_path="fake/path/screen.png"
    )

    assert timer.state == "PAUSED", (
        f"Assertion failed: state is {timer.state}, expected PAUSED"
    )
    assert len(timer.distractions) == 1, (
        "Assertion failed: incident counter did not increment"
    )
    print(
        f"[PASS] 4. Distraction recorded. Total logged incidents: {len(timer.distractions)}"
    )
    print(f"       Remaining time with applied penalty: {timer.get_time_string()}")

    print("\n--- Simulating return to focus ---")
    timer.resume()
    assert timer.state == "FOCUS", (
        f"Assertion failed: state is {timer.state}, expected FOCUS"
    )
    print(f"[PASS] 5. Session resumed. Active state: {timer.state}")

    print("\n--- Simulating session stop and reset ---")
    timer.stop()
    assert timer.state == "IDLE", (
        f"Assertion failed: state is {timer.state}, expected IDLE"
    )
    assert timer.remaining_seconds == 60, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 60"
    )
    print(
        f"[PASS] 6. Session stopped and reset. State: {timer.state}, Time: {timer.get_time_string()}"
    )

    print("\n--- Simulating mid-session join sync ---")
    timer.start(remaining_seconds=25)
    assert timer.state == "FOCUS", (
        f"Assertion failed: state is {timer.state}, expected FOCUS"
    )
    assert timer.remaining_seconds == 25, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 25"
    )
    assert timer.get_time_string() == "00:25", (
        f"Assertion failed: time is {timer.get_time_string()}, expected 00:25"
    )
    print(
        f"[PASS] 7. Mid-session sync verified. Current time: {timer.get_time_string()}"
    )

    print("\nAll unit tests passed successfully.")


if __name__ == "__main__":
    test_pomodoro_flow()
