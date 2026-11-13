import time

import cv2
import pyscreenshot

from core.cleaner import clear_test_gallery
from core.pomodoro import PomodoroTimer
from core.structure import (
    SHAME_GALLERY_PATH,
    TEST_GALLERY_PATH,
    get_next_image_index,
    initialize_directories,
)
from vision.camera import capture_frame
from vision.detector import detect_phone


def main():
    initialize_directories()
    clear_test_gallery()

    img_count = 0
    shame_img_count = get_next_image_index(SHAME_GALLERY_PATH, "shame_on_you_")
    print(f"Next image on the wall is: {shame_img_count}")

    user_focus = input("Enter focus duration in minutes (default is 25 min): ")
    if user_focus == "":
        focus_mins = 25
    else:
        focus_mins = int(user_focus)
    
    user_penalty = input("Enter focus duration in seconds (default is 30s): ")
    if user_penalty == "":
        penalty_secs = 30
    else:
        penalty_secs = int(user_penalty)
    
    timer = PomodoroTimer(focus_minutes = focus_mins, penalty_seconds = penalty_secs)
    timer.start()

    # phone detection
    while timer.state != "COMPLETED":
        timer.update_time()

        current_frame = capture_frame()

        if current_frame is None:
            print("Waiting for camera stream")
            time.sleep(2)
            continue

        file_path = f"{TEST_GALLERY_PATH}/test_image_{img_count:06}.png"
    
        print(f"Writing to {file_path}")
        cv2.imwrite(file_path, current_frame)        

        phone_used = detect_phone(current_frame)

        if phone_used:
            print("SENDING FILE TO WALL OF SHAME")

            # save the photo
            wall_path = f"{SHAME_GALLERY_PATH}/shame_on_you_{shame_img_count:06}.png"
            cv2.imwrite(wall_path, current_frame)

            # take a screenshot and save it
            screenshot = pyscreenshot.grab()
            screen_path = f"{SHAME_GALLERY_PATH}/desktop_shot_{shame_img_count:06}.png"
            screenshot.save(screen_path)

            timer.pause_for_distraction(wall_path, screen_path)
            shame_img_count += 1
        else:
            timer.resume()
            remaining_time = timer.get_time_string()
            print(f"Image checked, phone was not used. Remaining time: {remaining_time}")

        img_count = img_count + 1
        time.sleep(5)
        # TODO - find best sleep settings

main()
