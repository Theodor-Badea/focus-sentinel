from ultralytics import YOLO

model = YOLO("yolo26n.pt")

def detect_phone(frame):
    if frame is None:
        return False

    results = model(frame, verbose = False)

    for r in results:
       for box in r.boxes:
            # TODO - check https://docs.ultralytics.com/datasets/detect/coco for other objects the AI should detect

            if box.cls == 67 and box.conf >= 0.5:
                print("!!!!! Phone has been detected !!!!!")
                return True
                # TODO - print box.conf for debugging

    return False
