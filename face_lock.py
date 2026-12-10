"""Enroll and recognize faces from an AI Thinker ESP32-CAM over USB serial."""

import argparse
from pathlib import Path
import secrets
import shutil
import sys
import time
from urllib.request import urlopen

import cv2
import numpy as np
import serial

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models"
PEOPLE_DIR = ROOT / "enrolled"
MODELS = {
    "face_detection_yunet_2023mar.onnx": ("face_detection_yunet", 200_000),
    "face_recognition_sface_2021dec.onnx": ("face_recognition_sface", 30_000_000),
}
MODEL_BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
BAUD_RATE = 115200
SAMPLES = 5
MIN_FACE_PIXELS = 70
MATCH_THRESHOLD = 0.50
MATCH_MARGIN = 0.05
FRAMES_TO_OPEN = 3
FRAMES_TO_REARM = 3


def download_models():
    MODEL_DIR.mkdir(exist_ok=True)
    for filename, (folder, minimum_size) in MODELS.items():
        target = MODEL_DIR / filename
        if target.exists() and target.stat().st_size >= minimum_size:
            print(f"Already downloaded: {filename}")
            continue

        temporary = target.with_suffix(".part")
        print(f"Downloading {filename}...", flush=True)
        try:
            with urlopen(f"{MODEL_BASE}/{folder}/{filename}", timeout=45) as source:
                with temporary.open("wb") as output:
                    shutil.copyfileobj(source, output)
            if temporary.stat().st_size < minimum_size:
                raise OSError(f"Incomplete model download: {filename}")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


class CameraLink:
    def __init__(self, connection):
        self.connection = connection

    def handshake(self):
        self.connection.timeout = 0.8
        observed = ""
        for _ in range(10):
            challenge = secrets.token_hex(4).encode("ascii")
            self.connection.write(b"\nPING " + challenge + b"\n")
            deadline = time.monotonic() + 0.8
            while time.monotonic() < deadline:
                response = self.connection.read_until(size=100).strip()
                if response == b"FACELOCK READY " + challenge:
                    self.connection.timeout = 12
                    return
                if response:
                    observed = response.decode("ascii", errors="replace")
        raise OSError(
            f"ESP32-CAM did not report READY. Last reply: {observed or 'none'}. "
            "Check the serial port, board power, upload jumper, and PSRAM."
        )

    def frame(self):
        self.connection.write(b"FRAME\n")
        header = self.connection.read_until(size=100)
        if header.strip() == b"BUSY":
            return None
        if not header.endswith(b"\n") or not header.startswith(b"JPEG "):
            raise OSError(f"Camera capture failed. Reply: {header!r}")
        size = int(header.split()[1])
        if not 1 <= size <= 120_000:
            raise OSError(f"Invalid JPEG size: {size}")
        jpeg = self.connection.read(size)
        if len(jpeg) != size:
            raise OSError(f"Incomplete image: received {len(jpeg)} of {size} bytes.")
        image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise OSError("Could not decode the camera image.")
        return image

    def unlock(self):
        self.connection.write(b"OPEN\n")
        response = self.connection.read_until(size=100).strip()
        if response != b"OPENED":
            raise OSError(f"ESP32-CAM did not confirm unlock. Reply: {response!r}")


class FaceModels:
    def __init__(self):
        detector, recognizer = (str(MODEL_DIR / filename) for filename in MODELS)
        if not Path(detector).is_file() or not Path(recognizer).is_file():
            raise OSError("Models missing. Run: python face_lock.py download-models")
        self.detector = cv2.FaceDetectorYN.create(detector, "", (320, 240), 0.85)
        self.recognizer = cv2.FaceRecognizerSF.create(recognizer, "")

    def detect(self, image):
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(image)
        return [] if faces is None else faces

    def feature(self, image, face):
        aligned = self.recognizer.alignCrop(image, face)
        return self.recognizer.feature(aligned)

    def best_match(self, feature, people):
        scores = []
        for name, samples in people.items():
            best = max(self.recognizer.match(
                feature, sample, cv2.FaceRecognizerSF_FR_COSINE
            ) for sample in samples)
            scores.append((best, name))
        scores.sort(reverse=True)
        score, name = scores[0]
        similar_to_two_people = len(scores) > 1 and score - scores[1][0] < MATCH_MARGIN
        if score < MATCH_THRESHOLD or similar_to_two_people:
            return None, score
        return name, score


def face_is_close(face):
    return min(face[2], face[3]) >= MIN_FACE_PIXELS


def enrollment_issue(faces):
    if len(faces) == 0:
        return "No face detected. Face the camera in good light."
    if len(faces) > 1:
        return f"{len(faces)} faces detected. Keep only one in view."
    if not face_is_close(faces[0]):
        size = int(min(faces[0][2], faces[0][3]))
        return f"Move closer: face is {size} px, need {MIN_FACE_PIXELS} px."
    return None


def show_preview(image, faces, status):
    for face in faces:
        x, y, width, height = map(int, face[:4])
        cv2.rectangle(image, (x, y), (x + width, y + height), (0, 220, 255), 2)
    preview = cv2.resize(image, (640, 480))
    cv2.putText(preview, status, (12, 27), cv2.FONT_HERSHEY_SIMPLEX,
                0.65, (0, 255, 255), 2)
    cv2.imshow("Smart Face Lock", preview)


def preview_camera(camera, models):
    print("Camera preview. Click the window and press q to quit.")
    while True:
        image = camera.frame()
        if image is not None:
            faces = models.detect(image)
            status = enrollment_issue(faces) or "Face ready for enrollment"
            show_preview(image, faces, status)
        if cv2.waitKey(100 if image is None else 1) & 0xFF == ord("q"):
            return


def enroll(camera, models, name):
    PEOPLE_DIR.mkdir(exist_ok=True)
    target = PEOPLE_DIR / f"{name}.npy"
    if target.exists():
        raise OSError(f"{name} already exists. Choose another name or remove {target} first.")
    samples = []
    print("Make sure only the person being enrolled is in view.")
    print("Use good lighting and move slightly between samples.")
    while len(samples) < SAMPLES:
        input(f"Look at the camera and press Enter for sample {len(samples) + 1}/{SAMPLES}: ")
        image = camera.frame()
        if image is None:
            print("The latch is moving. Wait a moment and try again.")
            continue
        faces = models.detect(image)
        issue = enrollment_issue(faces)
        if issue:
            print(issue)
            continue
        samples.append(models.feature(image, faces[0]))
        print("Sample accepted.")
    np.save(target, np.stack(samples), allow_pickle=False)
    print(f"Enrolled {name} with {len(samples)} samples.")


class EntryGate:
    def __init__(self):
        self.candidate = None
        self.consecutive_matches = 0
        self.empty_frames = 0
        self.wait_for_empty_view = False

    def observe(self, name, face_count):
        self.empty_frames = self.empty_frames + 1 if face_count == 0 else 0
        if self.wait_for_empty_view:
            if self.empty_frames >= FRAMES_TO_REARM:
                self.wait_for_empty_view = False
            return False

        if name is None:
            self.candidate = None
            self.consecutive_matches = 0
            return False

        if name == self.candidate:
            self.consecutive_matches += 1
        else:
            self.candidate = name
            self.consecutive_matches = 1

        if self.consecutive_matches >= FRAMES_TO_OPEN:
            self.wait_for_empty_view = True
            self.candidate = None
            self.consecutive_matches = 0
            return True
        return False


def run(camera, models):
    people = {
        sample.stem: np.load(sample, allow_pickle=False)
        for sample in sorted(PEOPLE_DIR.glob("*.npy"))
    }
    if not people:
        raise OSError("No faces enrolled. Run enroll first.")

    gate = EntryGate()
    last_status = ""
    print("Monitoring. Press q in the preview or Ctrl+C here to quit.")
    while True:
        image = camera.frame()
        if image is None:
            if cv2.waitKey(100) & 0xFF == ord("q"):
                return
            continue

        faces = models.detect(image)
        name = None
        if len(faces) == 0:
            status = "Waiting for face"
        elif len(faces) > 1:
            status = "Access denied: multiple faces"
        elif not face_is_close(faces[0]):
            status = "Move closer"
        else:
            name, score = models.best_match(models.feature(image, faces[0]), people)
            if name is None:
                status = f"Access denied ({score:.2f})"
            elif gate.wait_for_empty_view:
                status = "Step out of view to rearm"
            else:
                status = f"Checking {name} ({score:.2f})"

        if gate.observe(name, len(faces)):
            camera.unlock()
            status = f"Access granted: {name}"

        if status != last_status:
            print(status, flush=True)
            last_status = status

        show_preview(image, faces, status)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("download-models")
    enroll_parser = actions.add_parser("enroll")
    enroll_parser.add_argument("--port", required=True)
    enroll_parser.add_argument("--name", required=True)
    preview_parser = actions.add_parser("preview")
    preview_parser.add_argument("--port", required=True)
    run_parser = actions.add_parser("run")
    run_parser.add_argument("--port", required=True)
    args = parser.parse_args()

    try:
        if args.action == "download-models":
            download_models()
            return 0

        if args.action == "enroll":
            valid_name = args.name.replace("_", "").replace("-", "")
            if not valid_name.isascii() or not valid_name.isalnum():
                parser.error("Use letters, digits, hyphens, or underscores in the name.")

        models = FaceModels()
        with serial.Serial(args.port, BAUD_RATE, write_timeout=2) as connection:
            camera = CameraLink(connection)
            camera.handshake()
            if args.action == "enroll":
                enroll(camera, models, args.name)
            elif args.action == "preview":
                preview_camera(camera, models)
            else:
                run(camera, models)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    except (OSError, ValueError, cv2.error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    finally:
        if args.action in ("preview", "run"):
            cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
