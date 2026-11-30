import os
import re
import time
from collections import deque
from datetime import datetime
from pathlib import Path
import cv2
import httpx
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage
from cv_engine.anpr_pipeline import ANPRPipeline

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class CameraWorker(QThread):
    frame_ready = Signal(str, QImage)
    status_changed = Signal(str, str)

    def __init__(self, camera_cfg: dict, pipeline: ANPRPipeline, backend_url: str, capture_dir: str | None = None):
        super().__init__()
        self.camera_cfg = camera_cfg
        self.pipeline = pipeline
        self.backend_url = backend_url.rstrip("/")
        self.capture_dir = capture_dir or str(PROJECT_ROOT / "captures")
        self._running = True
        self._frame_counter = 0
        self._last_sent: dict[str, float] = {}
        self._recent_plates: deque[tuple[str, float]] = deque(maxlen=50)

    def stop(self):
        self._running = False
        self.wait(3000)

    def run(self):
        cam_id = str(self.camera_cfg["id"])
        rtsp_url = self.camera_cfg["rtsp_url"]
        direction = self.camera_cfg["direction"]
        source = int(rtsp_url) if rtsp_url.isdigit() else rtsp_url

        while self._running:
            self.status_changed.emit(cam_id, "CONNECTING")
            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                self.status_changed.emit(cam_id, "DISCONNECTED - RETRYING")
                time.sleep(4)
                continue

            self.status_changed.emit(cam_id, "ONLINE")
            while self._running:
                ret, frame = cap.read()
                if not ret or frame is None:
                    self.status_changed.emit(cam_id, "SIGNAL LOST - RECONNECTING")
                    break

                self._frame_counter += 1
                annotated = frame.copy()

                # Process every 5th frame to keep GUI responsive and avoid redundant inference
                if self._frame_counter % 5 == 0:
                    try:
                        candidates = self.pipeline.process_frame(frame)
                    except Exception as exc:
                        print(f"[ANPR ERROR] process_frame failed: {exc}")
                        candidates = []
                    # Burst: if we got candidates, quickly grab a few more frames and pick best
                    if candidates:
                        burst_best = max(candidates, key=lambda c: (c.ocr_confidence, c.detection_confidence))
                        burst_frame = frame.copy()
                        for _ in range(2):
                            bret, bframe = cap.read()
                            if not bret or bframe is None:
                                break
                            try:
                                bcands = self.pipeline.process_frame(bframe)
                            except Exception as exc:
                                print(f"[ANPR ERROR] process_frame (burst) failed: {exc}")
                                bcands = []
                            if bcands:
                                bcand = max(bcands, key=lambda c: (c.ocr_confidence, c.detection_confidence))
                                if (bcand.ocr_confidence, bcand.detection_confidence) > (
                                    burst_best.ocr_confidence,
                                    burst_best.detection_confidence,
                                ):
                                    burst_best = bcand
                                    burst_frame = bframe.copy()
                        candidates = [burst_best]
                        print(
                            f"[ANPR] burst picked '{burst_best.plate_text}' "
                            f"det={burst_best.detection_confidence:.2f} ocr={burst_best.ocr_confidence:.2f}"
                        )
                        frame = burst_frame
                        annotated = burst_frame.copy()
                    if self._frame_counter % 150 == 0:
                        print(f"[ANPR DEBUG] cam={cam_id} frame={self._frame_counter} candidates={len(candidates)}")
                    for cand in candidates:
                        x1, y1, x2, y2 = cand.bbox
                        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 120), 2)
                        cv2.putText(
                            annotated,
                            f"{cand.plate_text} ({cand.ocr_confidence:.2f})",
                            (x1, max(20, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.7,
                            (0, 220, 120),
                            2,
                        )
                        # Voting: require same normalized core >= 2 times in recent window
                        core = re.sub(r"[^A-Z0-9]", "", cand.plate_text.upper())
                        now_ts = time.time()
                        self._recent_plates.append((core, now_ts))
                        # count recent (last ~2.5s)
                        recent_count = sum(1 for c, t in self._recent_plates if c == core and now_ts - t <= 2.5)
                        if recent_count < 2:
                            continue
                        plate_no_space = core
                        self._submit_if_cooled_down(cam_id, direction, frame, cand, override_plate=plate_no_space)
                rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb.shape
                qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
                self.frame_ready.emit(cam_id, qimg)
                time.sleep(0.02)

            cap.release()
            if self._running:
                time.sleep(3)

    def _submit_if_cooled_down(self, cam_id: str, direction: str, full_frame, cand, override_plate: str | None = None):
        plate_to_send = override_plate if override_plate else re.sub(r"[^A-Z0-9]", "", cand.plate_text.upper())
        now_ts = time.time()
        last = self._last_sent.get(plate_to_send, 0.0)
        if now_ts - last < 45.0:
            return
        self._last_sent[plate_to_send] = now_ts

        try:
            day_dir = os.path.join(self.capture_dir, datetime.now().strftime("%Y/%m/%d"))
            os.makedirs(day_dir, exist_ok=True)
            stamp = datetime.now().strftime("%H%M%S_%f")
            full_path = os.path.join(day_dir, f"{direction.lower()}_{plate_to_send}_{stamp}_full.jpg")
            crop_path = os.path.join(day_dir, f"{direction.lower()}_{plate_to_send}_{stamp}_crop.jpg")
            cv2.imwrite(full_path, full_frame)
            cv2.imwrite(crop_path, cand.cropped_bgr)
        except Exception as exc:
            print(f"[Capture/Save Error] {exc}")
            return

        try:
            httpx.post(
                f"{self.backend_url}/api/detections",
                json={
                    "plate_number": plate_to_send,
                    "camera_id": cam_id,
                    "direction": direction,
                    "detection_confidence": cand.detection_confidence,
                    "ocr_confidence": cand.ocr_confidence,
                    "image_path": full_path,
                    "cropped_image_path": crop_path,
                },
                timeout=4.0,
            )
        except Exception as exc:
            print(f"[Worker Submit Error] {exc}")
