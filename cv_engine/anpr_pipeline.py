import os
import re
from pathlib import Path
import cv2
import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]

@dataclass
class PlateCandidate:
    plate_text: str
    detection_confidence: float
    ocr_confidence: float
    bbox: Tuple[int, int, int, int]
    cropped_bgr: np.ndarray

class ANPRPipeline:
    """
    Modular Computer Vision pipeline:
    1. YOLOv8 license-plate-specific detector (configurable weights)
    2. Image preprocessing (crop, resize, CLAHE contrast, denoise, sharpen)
    3. PaddleOCR character extraction & Indonesian plate pattern normalization
    """
    def __init__(self, model_path: str = "models/yolov8_plate_id.pt", det_conf: float = 0.45):
        raw = Path(model_path)
        self.model_path = str(raw if raw.is_absolute() else PROJECT_ROOT / raw)
        self.det_conf = det_conf
        self.yolo_model = None
        self.ocr_engine = None
        self._load_models()

    def _load_models(self):
        if os.path.exists(self.model_path):
            try:
                from ultralytics import YOLO
                self.yolo_model = YOLO(self.model_path)
                print(f"[ANPR] YOLO model loaded: {self.model_path}")
            except Exception as exc:
                print(f"[ANPR WARNING] YOLO load failed ({self.model_path}): {exc}")
        else:
            # Explicit guard: never silently substitute COCO generic weights for plate detection
            print(f"[ANPR WARNING] License plate model weights not found at '{self.model_path}'. "
                  f"(cwd={os.getcwd()}) Place Indonesian LP YOLOv8 weights at this path to enable detection.")

        try:
            # Workaround: paddlepaddle 2.6.x can fail with newer protobuf descriptors.
            os.environ.setdefault("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", "python")
            from paddleocr import PaddleOCR
            self.ocr_engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
            print("[ANPR] PaddleOCR initialized")
        except Exception as exc:
            print(f"[ANPR WARNING] PaddleOCR initialization failed: {exc}")

    @staticmethod
    def preprocess_plate(crop_bgr: np.ndarray) -> np.ndarray:
        # Upscale small crops for cleaner OCR character segmentation
        h, w = crop_bgr.shape[:2]
        scale = max(1.0, 120.0 / max(h, 1))
        resized = cv2.resize(crop_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        # Contrast Limited Adaptive Histogram Equalization (handles night glare & shadows)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        contrast = clahe.apply(gray)

        # Mild bilateral denoising while preserving character edges
        denoised = cv2.bilateralFilter(contrast, 5, 50, 50)

        # Unsharp mask sharpening
        blurred = cv2.GaussianBlur(denoised, (0, 0), 1.2)
        sharpened = cv2.addWeighted(denoised, 1.5, blurred, -0.5, 0)
        return cv2.cvtColor(sharpened, cv2.COLOR_GRAY2BGR)

    @staticmethod
    def clean_indonesian_plate(raw_texts: List[Tuple[str, float]]) -> Tuple[str, float]:
        if not raw_texts:
            return "", 0.0
        from itertools import permutations

        tokens: List[Tuple[str, float]] = []
        for txt, conf in raw_texts:
            t = txt.strip().upper()
            if re.match(r"^\d{2}[.\-/]\d{2,4}$", t):
                continue
            cleaned = re.sub(r"[^A-Z0-9]", "", t)
            if not cleaned:
                continue
            tokens.append((cleaned, float(conf)))
        if not tokens:
            return "", 0.0

        plate_re = re.compile(r"^([A-Z]{1,2})(\d{1,4})([A-Z]{1,3})$")

        def format_plate(s: str) -> str:
            m = plate_re.match(s)
            return " ".join(p for p in m.groups() if p) if m else ""

        # Prefer a single OCR token that already forms a valid plate.
        for cleaned, conf in tokens:
            fmt = format_plate(cleaned)
            if fmt:
                return fmt, conf

        def search(seqs):
            best = ("", 0.0)
            seen = set()
            for seq in seqs:
                joined = "".join(c for c, _ in seq)
                if not joined or joined in seen:
                    continue
                seen.add(joined)
                fmt = format_plate(joined)
                if fmt:
                    avg = sum(c for _, c in seq) / len(seq)
                    if avg > best[1] or (avg == best[1] and len(joined) > len(best[0].replace(" ", ""))):
                        best = (fmt, avg)
            return best

        n = len(tokens)
        seqs = [tokens]
        if n <= 4:
            seqs.extend(list(p) for p in permutations(tokens))
        best = search(seqs)
        if best[0]:
            return best

        # Drop one noisy token, then retry.
        if 2 <= n <= 5:
            for i in range(n):
                sub = tokens[:i] + tokens[i + 1 :]
                sub_seqs = [sub]
                if len(sub) <= 4:
                    sub_seqs.extend(list(p) for p in permutations(sub))
                cand = search(sub_seqs)
                if cand[1] > best[1]:
                    best = cand
        return best

    def process_frame(self, frame_bgr: np.ndarray) -> List[PlateCandidate]:
        if self.yolo_model is None or self.ocr_engine is None:
            if not hasattr(self, "_warned_missing"):
                print(f"[ANPR WARNING] process_frame skipped: yolo={self.yolo_model is not None} ocr={self.ocr_engine is not None}")
                self._warned_missing = True
            return []

        results = self.yolo_model.predict(frame_bgr, conf=self.det_conf, verbose=False)
        candidates: List[PlateCandidate] = []
        h_img, w_img = frame_bgr.shape[:2]
        raw_boxes = 0

        for r in results:
            if r.boxes is None:
                continue
            for box in r.boxes:
                raw_boxes += 1
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                det_conf = float(box.conf[0])
                pad_x = int((x2 - x1) * 0.05)
                pad_y = int((y2 - y1) * 0.08)
                cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
                cx2, cy2 = min(w_img, x2 + pad_x), min(h_img, y2 + pad_y)

                crop = frame_bgr[cy1:cy2, cx1:cx2]
                if crop.size == 0:
                    continue

                processed = self.preprocess_plate(crop)
                ocr_res = self.ocr_engine.ocr(processed, cls=True)
                extracted: List[Tuple[str, float]] = []
                if ocr_res and ocr_res[0]:
                    for line in ocr_res[0]:
                        text, conf = line[1][0], line[1][1]
                        extracted.append((text, conf))

                plate_text, ocr_conf = self.clean_indonesian_plate(extracted)
                print(f"[ANPR DEBUG] det={det_conf:.2f} raw_ocr={extracted} clean='{plate_text}' ocr={ocr_conf:.2f}")
                if len(plate_text) >= 4:
                    candidates.append(
                        PlateCandidate(
                            plate_text=plate_text,
                            detection_confidence=det_conf,
                            ocr_confidence=ocr_conf,
                            bbox=(cx1, cy1, cx2, cy2),
                            cropped_bgr=crop,
                        )
                    )
        if raw_boxes and not candidates:
            print(f"[ANPR DEBUG] {raw_boxes} box(es) detected but no valid plate text extracted")
        return candidates
