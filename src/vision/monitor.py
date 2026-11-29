import asyncio
import json

import cv2
import pyscreenshot

from core.structure import (
    SHAME_GALLERY_PATH,
    TEST_GALLERY_PATH,
    get_next_image_index,
)
from vision.detector import detect_phone


class ShameMonitor:
    def __init__(self, client, db, log_callback=print):
        self.client = client
        self.db = db
        self.log_callback = log_callback

        self.session_id: int | None = None
        self._task: asyncio.Task | None = None
        self._cam: cv2.VideoCapture | None = None
        self._img_count = 0
        self._shame_img_count = get_next_image_index(
            SHAME_GALLERY_PATH, "shame_on_you_"
        )

    def _log(self, message: str) -> None:
        if self.log_callback:
            self.log_callback(message)

    def _open_camera(self) -> cv2.VideoCapture | None:
        if self._cam is None or not self._cam.isOpened():
            self._cam = cv2.VideoCapture(0)
        if not self._cam.isOpened():
            return None
        return self._cam

    def _close_camera(self) -> None:
        if self._cam is not None and self._cam.isOpened():
            self._cam.release()
        self._cam = None

    def _capture_frame_sync(self):
        cam = self._open_camera()
        if cam is None:
            return None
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
        try:
            while self.client.timer.state in ("FOCUS", "PAUSED"):
                frame = await asyncio.to_thread(self._capture_frame_sync)
                if frame is None:
                    self._log("[yellow]Waiting for camera stream...[/yellow]")
                    await asyncio.sleep(2)
                    continue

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

                    if self.client.websocket and self.client.room_code:
                        payload = {
                            "action": "SHAME_DETECTED",
                            "room_code": self.client.room_code,
                            "nickname": self.client.nickname,
                        }
                        await self.client.websocket.send(json.dumps(payload))
                        # TODO - check why the message was not sent to the server
                        # TODO - check why the timer was not stopped in the promodoro

                    self._shame_img_count += 1
                else:
                    self.client.timer.resume()

                await asyncio.sleep(5)

            if self.client.timer.state == "COMPLETED" and self.session_id is not None:
                self.db.complete_session(self.session_id)
                self._log(f"[green]Session #{self.session_id} marked COMPLETED.[/green]")
                self.session_id = None
        finally:
            await asyncio.to_thread(self._close_camera)
