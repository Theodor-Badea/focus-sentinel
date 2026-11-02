import time

import cv2

from vision.camera import capture_frame

TEST_DIR_PATH = "../data/shame_gallery/test"

def main():
    img_count = 0

    while True:
        current_frame = capture_frame()

        file_path = f"{TEST_DIR_PATH}/test_image_{img_count}.png"
    
        print(f"Writing to {file_path}")
        cv2.imwrite(file_path, current_frame)        

        img_count = img_count + 1
        time.sleep(5)

main()
