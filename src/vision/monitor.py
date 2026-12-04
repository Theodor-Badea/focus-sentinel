import asyncio
import os
import sys
import threading
from contextlib import contextmanager

os.environ.setdefault("OPENCV_LOG_LEVEL", "OFF")
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")

import cv2
import pyscreenshot

if hasattr(cv2, "setLogLevel"):
    cv2.setLogLevel(0)
elif hasattr(cv2, "utils") and hasattr(cv2.utils, "logging"):
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)

from core.structure import (
    SHAME_GALLERY_PATH,
    TEST_GALLERY_PATH,
    get_next_image_index,
)
from vision.detector import detect_phone

_STDERR_LOCK = threading.Lock()


@contextmanager
def _suppress_c_stderr():
    with _STDERR_LOCK:
        devnull_fd = None
        saved_stderr_fd = None
        try:
            stderr_fd = sys.__stderr__.fileno() if sys.__stderr__ is not None else 2
            saved_stderr_fd = os.dup(stderr_fd)
            devnull_fd = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull_fd, stderr_fd)
        except (OSError, ValueError, AttributeError):
            if saved_stderr_fd is not None:
                os.close(saved_stderr_fd)
                saved_stderr_fd = None
        try:
            yield
        finally:
            if saved_stderr_fd is not None:
                try:
                    stderr_fd = sys.__stderr__.fileno() if sys.__stderr__ is not None else 2
                    os.dup2(saved_stderr_fd, stderr_fd)
                except (OSError, ValueError, AttributeError):
                    pass
                os.close(saved_stderr_fd)
            if devnull_fd is not None:
                os.close(devnull_fd)


class ShameMonitor:
    def __init__(self, client, db, log_callback=print):
        self.client = client
        self.db = db
        self.log_callback = log_callback

        self.session_id: int | None = None
        self._task: asyncio.Task | None = None
        self._cam: cv2.VideoCapture | None = None
        self._img_count = 0
        self._reported_to_room = False
        self._shame_img_count = get_next_image_index(
            SHAME_GALLERY_PATH, "shame_on_you_"
        )

    def _log(self, message: str) -> None:
        if self.log_callback:
            self.log_callback(message)

    def _in_room(self) -> bool:
        return bool(self.client.websocket and self.client.room_code)

    def _open_camera(self) -> cv2.VideoCapture | None:
        with _suppress_c_stderr():
            if self._cam is None or not self._cam.isOpened():
                self._cam = cv2.VideoCapture(0)
            if not self._cam.isOpened():
                self._cam.release()
                self._cam = None
                return None
        return self._cam

    def _close_camera(self) -> None:
        if self._cam is not None:
            if self._cam.isOpened():
                self._cam.release()
            self._cam = None

    def _capture_frame_sync(self):
        cam = self._open_camera()
        if cam is None:
            return None
        with _suppress_c_stderr():
            ret, frame = cam.read()
        return frame if ret else None

    def _save_shame_evidence_sync(self, frame):
        wall_path = SHAME_GALLERY_PATH / f"shame_on_you_{self._shame_img_count:06}.png"
        screen_path = SHAME_GALLERY_PATH / f"desktop_shot_{self._shame_img_count:06}.png"

        cv2.imwrite(str(wall_path), frame)
        screenshot = pyscreenshot.grab()
        screenshot.save(str(screen_path))
        return str(wall_path), str(screen_path)

    def start(self, session_id: int | None) -> None:
        self.session_id = session_id
        self._reported_to_room = False
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        await asyncio.to_thread(self._close_camera)

    async def _run_loop(self) -> None:
        camera_unavailable_logged = False
        await asyncio.sleep(0.1)
        try:
            while self.client.timer.state in ("FOCUS", "PAUSED"):
                if self.client.timer.state == "PAUSED" and getattr(
                    self.client.timer, "manual_paused", False
                ):
                    await asyncio.sleep(1)
                    continue

                frame = await asyncio.to_thread(self._capture_frame_sync)
                if frame is None:
                    if not camera_unavailable_logged:
                        self._log(
                            "[yellow]Camera stream unavailable (waiting in background)...[/yellow]"
                        )
                        camera_unavailable_logged = True
                    await asyncio.sleep(3)
                    continue

                if camera_unavailable_logged:
                    self._log("[green]Camera stream connected.[/green]")
                    camera_unavailable_logged = False

                test_path = TEST_GALLERY_PATH / f"test_image_{self._img_count:06}.png"
                await asyncio.to_thread(cv2.imwrite, str(test_path), frame)
                self._img_count += 1

                phone_used = await asyncio.to_thread(detect_phone, frame)
                if phone_used:
                    wall_path, screen_path = await asyncio.to_thread(
                        self._save_shame_evidence_sync, frame
                    )

                    if self.session_id is not None:
                        self.db.save_distraction(self.session_id, wall_path, screen_path)

                    self.client.timer.pause_for_distraction(wall_path, screen_path)
                    self._log("[bold red]Phone detected! Timer paused & saved to Wall of Shame.[/bold red]")

                    if self._in_room() and not self._reported_to_room:
                        await self.client.send_shame_detected()
                        self._reported_to_room = True

                    self._shame_img_count += 1
                elif self._in_room():
                    # The room resumes only when the server says so.
                    if self._reported_to_room:
                        await self.client.send_shame_cleared()
                        self._reported_to_room = False
                else:
                    self.client.timer.resume()

                await asyncio.sleep(3)

            if self.client.timer.state == "COMPLETED" and self.session_id is not None:
                self.db.complete_session(self.session_id)
                self._log(f"[green]Session #{self.session_id} marked COMPLETED.[/green]")
                self.session_id = None
        finally:
            await asyncio.to_thread(self._close_camera)
