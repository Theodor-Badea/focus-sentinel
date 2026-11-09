import time

import cv2
import pyscreenshot

from core.cleaner import clear_test_gallery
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

    # phone detection
    while True:
        current_frame = capture_frame()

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

            # TODO  - stop the promodoro
            shame_img_count += 1
        else:
            print("Image checked, phone was not used")

        img_count = img_count + 1
        time.sleep(5)
        # TODO - find best sleep settings

main()
