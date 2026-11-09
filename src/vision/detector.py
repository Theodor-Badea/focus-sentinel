from ultralytics import YOLO

model = YOLO("yolo26n.pt")

def detect_phone(frame):
    if frame is None:
        return False

    results = model(frame, verbose = False)
    phone_found_in_list = False

    for r in results:
       for box in r.boxes:
            # TODO - check https://docs.ultralytics.com/datasets/detect/coco for other objects the AI should detect

            if box.cls == 67:
                phone_found_in_list = True
                print(f"Detector.py: Confidence is: {box.conf.item() * 100:.2f}")

            if box.cls == 67 and box.conf >= 0.5:
                print("Detector.py: !!!!! Phone has been detected !!!!!")
                return True
    
    if phone_found_in_list is False:
        print("Detector.py: Phone is not in the list of items")

    return False
