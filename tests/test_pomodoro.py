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

    print("\n--- Simulating break session ---")
    timer = PomodoroTimer(focus_minutes=1, penalty_seconds=10, break_minutes=2)
    timer.start_break()
    assert timer.state == "BREAK", (
        f"Assertion failed: state is {timer.state}, expected BREAK"
    )
    assert timer.remaining_seconds == 120, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 120"
    )
    assert timer.get_time_string() == "02:00", (
        f"Assertion failed: time is {timer.get_time_string()}, expected 02:00"
    )

    # Distractions should be ignored during a break
    timer.pause_for_distraction(
        wall_path="fake/wall.png", screen_path="fake/screen.png"
    )
    assert timer.state == "BREAK", (
        f"Assertion failed: state changed to {timer.state} during break"
    )
    assert len(timer.distractions) == 0, (
        "Assertion failed: distraction should not be recorded during break"
    )
    print("[PASS] 8. Break start and distraction immunity verified.")

    print("\n--- Simulating mid-break sync and completion ---")
    timer.start_break(remaining_seconds=1)
    assert timer.remaining_seconds == 1, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 1"
    )
    time.sleep(1.1)
    timer.update_time()
    assert timer.state == "IDLE", (
        f"Assertion failed: state is {timer.state}, expected IDLE after break ends"
    )
    assert timer.remaining_seconds == 60, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 60"
    )
    print("[PASS] 9. Mid-break sync and automatic reset to IDLE verified.")

    print("\n--- Simulating manual vs room pause ---")
    timer = PomodoroTimer(focus_minutes=1, penalty_seconds=10)
    timer.start()
    timer.pause(manual=False)
    assert timer.state == "PAUSED", (
        f"Assertion failed: state is {timer.state}, expected PAUSED"
    )
    assert timer.manual_paused is False, (
        "Assertion failed: manual_paused should be False for room/shame pause"
    )
    timer.pause(manual=True)
    assert timer.manual_paused is True, (
        "Assertion failed: manual_paused should update to True on host manual pause"
    )
    print("[PASS] 10. Manual vs non-manual pause flags verified.")

    print("\n--- Simulating server remaining time sync ---")
    timer.resume(manual=True)
    timer.sync_remaining(42.5)
    assert timer.remaining_seconds == 42.5, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 42.5"
    )
    timer.stop()
    timer.sync_remaining(15.0)
    assert timer.remaining_seconds == 60, (
        "Assertion failed: sync_remaining should do nothing when IDLE"
    )
    print("[PASS] 11. Server remaining time sync verified.")

    print("\n--- Simulating server-forced completion ---")
    timer.start(remaining_seconds=30)
    timer.complete()
    assert timer.state == "COMPLETED", (
        f"Assertion failed: state is {timer.state}, expected COMPLETED"
    )
    assert timer.remaining_seconds == 0, (
        f"Assertion failed: remaining_seconds is {timer.remaining_seconds}, expected 0"
    )
    assert timer.manual_paused is False, (
        "Assertion failed: manual_paused should be False when COMPLETED"
    )
    print("[PASS] 12. Server-forced completion verified.")

    print("\nAll unit tests passed successfully.")


if __name__ == "__main__":
    test_pomodoro_flow()
