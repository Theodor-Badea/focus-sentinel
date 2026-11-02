# OpenCV fix for HyprLand
Force OpenCV's GUI window to use XWayland (XCB) by setting an environment variable when running your script:

```bash
QT_QPA_PLATFORM=xcb python3 src/vision/camera.py
```
