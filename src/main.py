import asyncio
import json

import cv2
import pyscreenshot

from core.cleaner import clear_test_gallery
from core.database import DatabaseManager
from core.structure import (
    SHAME_GALLERY_PATH,
    TEST_GALLERY_PATH,
    get_next_image_index,
    initialize_directories,
)
from remote.client import StudyRoomClient
from vision.camera import capture_frame
from vision.detector import detect_phone


async def main():
    initialize_directories()
    clear_test_gallery()

    db = DatabaseManager()
    current_session_id = None

    img_count = 0
    shame_img_count = get_next_image_index(SHAME_GALLERY_PATH, "shame_on_you_")
    print(f"Next image on the wall is: {shame_img_count}")

    # Room setup and client initialization
    nickname = input("Enter your nickname: ").strip() or "Anonymous"
    client = StudyRoomClient(nickname)

    while True:
        choice = (
            input("Do you want to (c)reate a room or (j)oin an existing room? [c/j]: ")
            .strip()
            .lower()
        )

        if choice == "j":
            room_code = input("Enter 4-character room code: ").strip().upper()
            action_payload = {
                "action": "JOIN_ROOM",
                "nickname": nickname,
                "room_code": room_code,
            }
            break
        elif choice == "c":
            user_focus = input("Enter focus duration in minutes (default is 25 min): ")
            if user_focus == "":
                focus_mins = 25
            else:
                focus_mins = int(user_focus)

            user_penalty = input("Enter penalty duration in seconds (default is 30s): ")
            if user_penalty == "":
                penalty_secs = 30
            else:
                penalty_secs = int(user_penalty)

            # Save session in database
            current_session_id = db.save_new_session(nickname, focus_mins)

            # TODO - add a break duration so we can loop the focus sessions

            action_payload = {
                "action": "CREATE_ROOM",
                "nickname": nickname,
                "focus_minutes": focus_mins,
                "penalty_seconds": penalty_secs,
            }
            break
        else:
            print("Not an option. Choose 'c' or 'j'.")

    # Connect to server
    default_uri = "ws://localhost:8765"
    uri = (
        input(f"Enter URI: ")
        .strip()
        .lower()
    )

    if uri == "":
        uri = default_uri

    await client.connect(uri, action_payload)

    # Wait for the settings to sync
    await asyncio.sleep(0.5)

    # Start the local timer
    client.timer.start()

    try:
        # TODO - loop the focus sessions (focus + break + focus + break...)
        while client.timer.state != "COMPLETED":
            # TODO - add a session counter
            client.timer.update_time()

            current_frame = capture_frame()

            if current_frame is None:
                print("Waiting for camera stream")
                await asyncio.sleep(2)
                continue

            file_path = f"{TEST_GALLERY_PATH}/test_image_{img_count:06}.png"
            print(f"Writing to {file_path}")
            cv2.imwrite(file_path, current_frame)

            phone_used = detect_phone(current_frame)

            if phone_used:
                print("SENDING FILE TO WALL OF SHAME")

                # Save the photo
                wall_path = (
                    f"{SHAME_GALLERY_PATH}/shame_on_you_{shame_img_count:06}.png"
                )
                cv2.imwrite(wall_path, current_frame)

                # Take a screenshot and save it
                screenshot = pyscreenshot.grab()
                screen_path = (
                    f"{SHAME_GALLERY_PATH}/desktop_shot_{shame_img_count:06}.png"
                )
                screenshot.save(screen_path)

                if current_session_id is not None:
                    db.save_distraction(current_session_id, wall_path, screen_path)
                # Update local timer and apply penalty
                client.timer.pause_for_distraction(wall_path, screen_path)

                # Broadcast infraction to the room via WebSocket if connected
                if client.websocket and client.room_code:
                    shame_payload = {
                        "action": "SHAME_DETECTED",
                        "room_code": client.room_code,
                        "nickname": client.nickname,
                    }
                    await client.websocket.send(json.dumps(shame_payload))

                shame_img_count += 1
            else:
                client.timer.resume()
                remaining_time = client.timer.get_time_string()
                print(
                    f"Image checked, phone was not used. Remaining time: {remaining_time}"
                )

            img_count = img_count + 1
            await asyncio.sleep(5)

            if current_session_id is not None:
                db.complete_session(current_session_id)
                print("Session marked as COMPLETED in the database!")

    finally:
        if client.websocket:
            await client.websocket.close()


if __name__ == "__main__":
    asyncio.run(main())
