import time

import cv2

from vision.camera import capture_frame
from vision.detector import detect_phone

# TODO - create testing directory if it does not exit
# TODO - clear testing directory
TEST_DIR_PATH = "../data/shame_gallery/test"
WALL_OF_SHAME_PATH = "../data/shame_gallery"

def main():
    img_count = 0

    # phone detection
    while True:
        current_frame = capture_frame()

        file_path = f"{TEST_DIR_PATH}/test_image_{img_count}.png"
    
        print(f"Writing to {file_path}")
        cv2.imwrite(file_path, current_frame)        

        phone_used = detect_phone(current_frame)

        if phone_used:
            print("SENDING FILE TO WALL OF SHAME")
            # TODO - create a new counter for wall of shame
            file_path = f"{WALL_OF_SHAME_PATH}/shame_on_you_{img_count}.png"
            cv2.imwrite(file_path, current_frame)
            # TODO  - stop the promodoro
        else:
            print("Image checked, phone was not used")

        img_count = img_count + 1
        time.sleep(5)
        # TODO - find best sleep settings

main()
