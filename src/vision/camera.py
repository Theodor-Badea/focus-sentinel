import cv2

# TODO - fix it so it works from every dir
WALL_OF_SHAME_PATH = "../../data/shame_gallery"

cam = cv2.VideoCapture(0)

cv2.namedWindow("test")

img_counter = 0

while True:
    ret, frame = cam.read()
    if not ret:
        print("failed to grab frame")
        break
    cv2.imshow("test", frame)

    k = cv2.waitKey(1)
    if k % 256 == 27:
        # ESC pressed
        print("Escape hit, closing...")
        break
    elif k % 256 == 32:
        # SPACE pressed
        # TODO - find a better naming convention
        img_name = f"{WALL_OF_SHAME_PATH}/opencv_frame_{img_counter}.png"
        cv2.imwrite(img_name, frame)
        print(f"{img_counter} written to {img_name}!")
        img_counter += 1

cam.release()

cv2.destroyAllWindows()
