import cv2


def capture_frame():
    # Open webcam (0 is the default one)
    cam = cv2.VideoCapture(0)
    
    if not cam.isOpened():
        print("Error: Camera could not be opened.")
        return None

    ret, frame = cam.read()

    cam.release()

    if not ret:
        print("failed to grab frame")
        return None

    return frame
