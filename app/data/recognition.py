
from pathlib import Path

import cv2
import numpy as np

from app.database import get_connection, DATA_DIR


MODEL_DIR = DATA_DIR / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "lbph_model.yml"
LABELS_PATH = MODEL_DIR / "labels.npy"


def train_model():
    if not hasattr(cv2, "face"):
        raise RuntimeError(
            "Modul cv2.face tidak tersedia. "
            "Pasang opencv-contrib-python terlebih dahulu."
        )

    images = []
    labels = []
    label_to_student = {}

    with get_connection() as connection:
        students = connection.execute(
            "SELECT id, nim, name, face_image FROM students"
        ).fetchall()

    for student in students:
        image_path = Path(student["face_image"])

        if not image_path.exists():
            continue

        image = cv2.imread(
            str(image_path),
            cv2.IMREAD_GRAYSCALE
        )

        if image is None:
            continue

        faces = cv2.CascadeClassifier(
            cv2.data.haarcascades
            + "haarcascade_frontalface_default.xml"
        ).detectMultiScale(
            image,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(40, 40)
        )

        if len(faces) == 0:
            continue

        # Pilih wajah terbesar pada foto.
        x, y, w, h = max(
            faces,
            key=lambda box: box[2] * box[3]
        )

        face_image = image[y:y + h, x:x + w]
        face_image = cv2.resize(face_image, (200, 200))

        label = int(student["id"])

        images.append(face_image)
        labels.append(label)

        label_to_student[label] = {
            "nim": student["nim"],
            "name": student["name"]
        }

    if not images:
        raise RuntimeError(
            "Belum ada foto wajah mahasiswa yang bisa dilatih."
        )

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.train(images, np.array(labels, dtype=np.int32))
    recognizer.save(str(MODEL_PATH))

    np.save(LABELS_PATH, label_to_student)

    return len(images)


def load_model():
    if not MODEL_PATH.exists() or not LABELS_PATH.exists():
        return None, {}

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(str(MODEL_PATH))

    labels = np.load(
        LABELS_PATH,
        allow_pickle=True
    ).item()

    return recognizer, labels


def recognize_face(face_image, recognizer, labels):
    if recognizer is None:
        return None

    face_image = cv2.resize(face_image, (200, 200))

    label, confidence = recognizer.predict(face_image)

    # Nilai confidence lebih kecil biasanya berarti lebih mirip.
    # Ambang ini nilai awal dan harus diuji dengan data nyata.
    if confidence > 65:
        return None

    return labels.get(int(label))