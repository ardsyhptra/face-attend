
from pathlib import Path
import sqlite3

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import HTMLResponse


# =====================================================
# KONFIGURASI DAN DATABASE
# =====================================================

app = FastAPI(title="FaceAttend")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
FACES_DIR = DATA_DIR / "faces"
DB_PATH = DATA_DIR / "faceattend.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
FACES_DIR.mkdir(parents=True, exist_ok=True)


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nim TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                face_image TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
                attended_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                UNIQUE(student_id, attendance_date),
                FOREIGN KEY(student_id) REFERENCES students(id)
            )
        """)


init_db()


# =====================================================
# MODEL DETEKSI WAJAH
# =====================================================

cascade_path = (
    cv2.data.haarcascades
    + "haarcascade_frontalface_default.xml"
)

face_detector = cv2.CascadeClassifier(cascade_path)

if face_detector.empty():
    raise RuntimeError("Model deteksi wajah gagal dimuat.")


# =====================================================
# MODEL PENGENALAN WAJAH LBPH
# =====================================================

recognizer = None
student_labels = {}


def train_model():
    """Melatih LBPH menggunakan foto mahasiswa di database."""

    global recognizer, student_labels

    if not hasattr(cv2, "face"):
        raise RuntimeError(
            "Modul cv2.face tidak tersedia. "
            "Pasang opencv-contrib-python."
        )

    images = []
    labels = []
    new_student_labels = {}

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

        detected_faces = face_detector.detectMultiScale(
            image,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(40, 40)
        )

        if len(detected_faces) == 0:
            continue

        # Pilih wajah terbesar dalam foto.
        x, y, w, h = max(
            detected_faces,
            key=lambda box: box[2] * box[3]
        )

        face_image = image[y:y + h, x:x + w]
        face_image = cv2.resize(face_image, (200, 200))

        label = int(student["id"])

        images.append(face_image)
        labels.append(label)

        new_student_labels[label] = {
            "nim": student["nim"],
            "name": student["name"]
        }

    if not images:
        recognizer = None
        student_labels = {}
        return 0

    new_recognizer = cv2.face.LBPHFaceRecognizer_create()

    new_recognizer.train(
        images,
        np.array(labels, dtype=np.int32)
    )

    recognizer = new_recognizer
    student_labels = new_student_labels

    return len(images)


def recognize_face(face_image):
    """Mengembalikan identitas jika wajah cukup mirip."""

    if recognizer is None:
        return None

    face_image = cv2.resize(face_image, (200, 200))

    label, confidence = recognizer.predict(face_image)

    # Nilai awal untuk pengujian, bukan jaminan identitas.
    if confidence > 65:
        return None

    return student_labels.get(int(label))


# Muat model ketika server dimulai.
try:
    train_model()
except Exception as error:
    print("Model pengenalan belum siap:", error)


# =====================================================
# HALAMAN WEB
# =====================================================

@app.get("/api/students")
def list_students():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, nim, name, created_at
            FROM students
            ORDER BY name COLLATE NOCASE
        """).fetchall()
    return {"students": [dict(row) for row in rows]}


@app.get("/api/attendance")
def list_attendance():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT attendance.id, students.nim, students.name,
                   attendance.attendance_date, attendance.attended_at
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            ORDER BY attendance.attended_at DESC
            LIMIT 1000
        """).fetchall()
    return {"records": [dict(row) for row in rows]}


@app.get("/api/stats")
def attendance_stats():
    with get_connection() as connection:
        total_students = connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]
        attended_today = connection.execute("""
            SELECT COUNT(*) FROM attendance
            WHERE attendance_date = date('now', 'localtime')
        """).fetchone()[0]
        latest = connection.execute("""
            SELECT students.name, attendance.attended_at
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            ORDER BY attendance.attended_at DESC LIMIT 5
        """).fetchall()
    return {
        "total_students": total_students,
        "attended_today": attended_today,
        "latest": [dict(row) for row in latest],
    }


@app.post("/api/attendance")
def mark_attendance(nim: str = Form(...)):
    nim = nim.strip()
    if not nim:
        raise HTTPException(status_code=400, detail="NIM wajib diisi.")

    with get_connection() as connection:
        student = connection.execute(
            "SELECT id, nim, name FROM students WHERE nim = ?", (nim,)
        ).fetchone()
        if student is None:
            raise HTTPException(status_code=404, detail="Mahasiswa tidak ditemukan.")

        try:
            connection.execute("""
                INSERT INTO attendance (student_id)
                VALUES (?)
            """, (student["id"],))
            recorded = True
        except sqlite3.IntegrityError:
            recorded = False

        record = connection.execute("""
            SELECT attendance_date, attended_at
            FROM attendance
            WHERE student_id = ?
              AND attendance_date = date('now', 'localtime')
        """, (student["id"],)).fetchone()

    return {
        "recorded": recorded,
        "message": "Absensi berhasil dicatat." if recorded else "Mahasiswa sudah tercatat hadir hari ini.",
        "student": {"nim": student["nim"], "name": student["name"]},
        "attendance_date": record["attendance_date"],
        "attended_at": record["attended_at"],
    }


@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html>
    <html lang="id">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport"
              content="width=device-width, initial-scale=1">

        <title>FaceAttend</title>

        <style>
            * {
                box-sizing: border-box;
            }

            body {
                font-family: Arial, sans-serif;
                background: #f1f5f9;
                color: #172033;
                margin: 0;
                padding: 30px 16px;
            }

            .container {
                max-width: 760px;
                margin: auto;
                background: white;
                padding: 24px;
                border-radius: 16px;
                box-shadow: 0 4px 20px rgba(0,0,0,0.06);
            }

            h1 {
                color: #2563eb;
            }

            .camera {
                position: relative;
                background: #111827;
                border-radius: 12px;
                overflow: hidden;
                margin: 20px 0;
                line-height: 0;
            }

            video {
                width: 100%;
                display: block;
                transform: scaleX(-1);
            }

            canvas#overlay {
                position: absolute;
                inset: 0;
                width: 100%;
                height: 100%;
                pointer-events: none;
            }

            label {
                display: inline-block;
                margin-bottom: 6px;
                font-weight: bold;
            }

            input {
                width: 100%;
                padding: 12px;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                font-size: 15px;
                margin-bottom: 16px;
            }

            button {
                padding: 12px 16px;
                margin: 4px 4px 4px 0;
                border: 0;
                border-radius: 8px;
                background: #2563eb;
                color: white;
                cursor: pointer;
                font-size: 14px;
            }

            button:hover {
                background: #1d4ed8;
            }

            button:disabled {
                opacity: 0.6;
                cursor: not-allowed;
            }

            .secondary {
                background: #475569;
            }

            #status, #registerStatus {
                padding: 12px;
                background: #f1f5f9;
                border-radius: 8px;
                line-height: 1.5;
                overflow-wrap: anywhere;
            }

            .note {
                color: #64748b;
                font-size: 13px;
                line-height: 1.5;
            }

            hr {
                border: 0;
                border-top: 1px solid #e2e8f0;
                margin: 28px 0;
            }
        </style>
    </head>

    <body>
        <main class="container">
            <h1>FaceAttend</h1>
            <p>Absensi Mahasiswa dengan Pengenalan Wajah</p>

            <h2>Kamera Pengenalan Wajah</h2>

            <div class="camera">
                <video id="video" autoplay playsinline muted></video>
                <canvas id="overlay"></canvas>
            </div>

            <button onclick="startCamera()">
                Aktifkan Kamera
            </button>

            <button class="secondary" onclick="stopCamera()">
                Matikan Kamera
            </button>

            <p id="status">Kamera belum diaktifkan.</p>

            <hr>

            <h2>Registrasi Mahasiswa</h2>

            <p class="note">
                Isi NIM dan nama mahasiswa, aktifkan kamera,
                lalu ambil foto wajah untuk mendaftar.
            </p>

            <form id="registerForm">
                <label for="nim">NIM</label>
                <input
                    id="nim"
                    type="text"
                    maxlength="50"
                    required
                    placeholder="Masukkan NIM"
                >

                <label for="name">Nama Mahasiswa</label>
                <input
                    id="name"
                    type="text"
                    maxlength="100"
                    required
                    placeholder="Masukkan nama lengkap"
                >

                <button type="button" onclick="captureFace()">
                    Ambil Foto Wajah
                </button>

                <p id="registerStatus">
                    Belum ada foto yang diambil.
                </p>

                <button id="registerButton" type="submit">
                    Daftarkan Mahasiswa
                </button>
            </form>

            <canvas id="photoCanvas" hidden></canvas>

            <p class="note">
                Gunakan foto dengan izin pemiliknya. Data wajah
                disimpan secara lokal pada komputer ini.
            </p>
        </main>

        <script>
            const video = document.getElementById("video");
            const canvas = document.getElementById("overlay");
            const ctx = canvas.getContext("2d");

            const statusText = document.getElementById("status");
            const registerStatus =
                document.getElementById("registerStatus");

            const photoCanvas =
                document.getElementById("photoCanvas");

            let stream = null;
            let timer = null;
            let busy = false;
            let capturedPhoto = null;

            // ---------------------------------------------
            // KAMERA
            // ---------------------------------------------

            async function startCamera() {
                if (stream) return;

                try {
                    stream =
                        await navigator.mediaDevices.getUserMedia({
                            video: { facingMode: "user" },
                            audio: false
                        });

                    video.srcObject = stream;
                    await video.play();

                    canvas.width = video.videoWidth;
                    canvas.height = video.videoHeight;

                    statusText.textContent =
                        "Kamera aktif. Mendeteksi wajah...";

                    timer = setInterval(detectFace, 600);

                } catch (error) {
                    if (stream) {
                        stream.getTracks().forEach(
                            track => track.stop()
                        );
                    }

                    stream = null;

                    statusText.textContent =
                        "Kamera gagal dibuka: " + error.message;
                }
            }

            // ---------------------------------------------
            // DETEKSI DAN PENGENALAN WAJAH
            // ---------------------------------------------

            async function detectFace() {
                if (!stream || busy || !video.videoWidth) {
                    return;
                }

                busy = true;

                try {
                    const frame = document.createElement("canvas");

                    frame.width = 480;
                    frame.height = Math.round(
                        480 * video.videoHeight / video.videoWidth
                    );

                    const frameCtx = frame.getContext("2d");

                    frameCtx.drawImage(
                        video, 0, 0, frame.width, frame.height
                    );

                    const blob = await new Promise(resolve => {
                        frame.toBlob(
                            resolve, "image/jpeg", 0.75
                        );
                    });

                    if (!blob) {
                        throw new Error("Gagal mengambil gambar.");
                    }

                    const form = new FormData();
                    form.append("file", blob, "frame.jpg");

                    const response = await fetch("/api/detect", {
                        method: "POST",
                        body: form
                    });

                    const result = await response.json();

                    if (!response.ok) {
                        throw new Error(
                            result.detail || "Deteksi gagal."
                        );
                    }

                    ctx.clearRect(
                        0, 0, canvas.width, canvas.height
                    );

                    const scaleX = canvas.width / frame.width;
                    const scaleY = canvas.height / frame.height;

                    let knownFaces = 0;

                    ctx.lineWidth = 3;
                    ctx.font = "bold 16px Arial";
                    ctx.textAlign = "left";
                    ctx.direction = "ltr";

                    for (const face of result.faces) {
                        const [x, y, w, h] = face.box;

                        // Posisi kotak mengikuti video cermin.
                        const mirroredX =
                            canvas.width - (x + w) * scaleX;

                        const drawY = y * scaleY;
                        const drawW = w * scaleX;
                        const drawH = h * scaleY;

                        const known = Boolean(face.name);

                        if (known) {
                            knownFaces++;
                            ctx.strokeStyle = "#22c55e";
                            ctx.fillStyle = "#22c55e";
                        } else {
                            ctx.strokeStyle = "#f97316";
                            ctx.fillStyle = "#f97316";
                        }

                        ctx.strokeRect(
                            mirroredX, drawY, drawW, drawH
                        );

                        const label = known
                            ? face.name + " (" + face.nim + ")"
                            : "Wajah tidak dikenal";

                        ctx.fillText(
                            label,
                            Math.max(0, mirroredX),
                            Math.max(22, drawY - 8)
                        );
                    }

                    if (result.faces.length === 0) {
                        statusText.textContent =
                            "Belum ada wajah terdeteksi.";
                    } else if (knownFaces > 0) {
                        statusText.textContent =
                            "Mahasiswa dikenali: " + knownFaces;
                    } else {
                        statusText.textContent =
                            "Wajah terdeteksi, tetapi belum dikenali.";
                    }

                } catch (error) {
                    statusText.textContent = error.message;

                } finally {
                    busy = false;
                }
            }

            // ---------------------------------------------
            // AMBIL FOTO REGISTRASI
            // ---------------------------------------------

            async function captureFace() {
                if (!stream || !video.videoWidth) {
                    registerStatus.textContent =
                        "Aktifkan kamera terlebih dahulu.";
                    return;
                }

                photoCanvas.width = video.videoWidth;
                photoCanvas.height = video.videoHeight;

                const photoCtx = photoCanvas.getContext("2d");

                photoCtx.drawImage(
                    video,
                    0, 0,
                    photoCanvas.width,
                    photoCanvas.height
                );

                capturedPhoto = await new Promise(resolve => {
                    photoCanvas.toBlob(
                        resolve, "image/jpeg", 0.9
                    );
                });

                registerStatus.textContent = capturedPhoto
                    ? "Foto berhasil diambil. Silakan daftar."
                    : "Gagal mengambil foto.";
            }

            // ---------------------------------------------
            // REGISTRASI MAHASISWA
            // ---------------------------------------------

            document.getElementById("registerForm")
                .addEventListener("submit", async function(event) {
                    event.preventDefault();

                    const nim =
                        document.getElementById("nim").value.trim();

                    const name =
                        document.getElementById("name").value.trim();

                    const button =
                        document.getElementById("registerButton");

                    if (!stream) {
                        registerStatus.textContent =
                            "Aktifkan kamera terlebih dahulu.";
                        return;
                    }

                    if (!capturedPhoto) {
                        registerStatus.textContent =
                            "Ambil foto wajah terlebih dahulu.";
                        return;
                    }

                    const formData = new FormData();
                    formData.append("nim", nim);
                    formData.append("name", name);
                    formData.append(
                        "file", capturedPhoto, "face.jpg"
                    );

                    button.disabled = true;

                    try {
                        registerStatus.textContent =
                            "Mendaftarkan dan melatih model...";

                        const response = await fetch("/api/register", {
                            method: "POST",
                            body: formData
                        });

                        const result = await response.json();

                        if (!response.ok) {
                            throw new Error(
                                result.detail || "Registrasi gagal."
                            );
                        }

                        registerStatus.textContent = result.message;

                        document.getElementById(
                            "registerForm"
                        ).reset();

                        capturedPhoto = null;

                    } catch (error) {
                        registerStatus.textContent = error.message;

                    } finally {
                        button.disabled = false;
                    }
                });

            // ---------------------------------------------
            // MATIKAN KAMERA
            // ---------------------------------------------

            function stopCamera() {
                if (timer) {
                    clearInterval(timer);
                }

                timer = null;
                busy = false;

                if (stream) {
                    stream.getTracks().forEach(
                        track => track.stop()
                    );
                }

                stream = null;
                video.srcObject = null;

                ctx.clearRect(
                    0, 0, canvas.width, canvas.height
                );

                statusText.textContent =
                    "Kamera telah dimatikan.";
            }

            window.addEventListener("pagehide", stopCamera);
        </script>
    </body>
    </html>
    """


# =====================================================
# API DETEKSI DAN PENGENALAN
# =====================================================

@app.post("/api/detect")
async def detect_face(file: UploadFile = File(...)):
    if file.content_type not in ("image/jpeg", "image/png"):
        raise HTTPException(
            status_code=400,
            detail="Format gambar harus JPEG atau PNG."
        )

    image_bytes = await file.read()

    if not image_bytes or len(image_bytes) > 2_000_000:
        raise HTTPException(
            status_code=400,
            detail="Gambar kosong atau ukurannya melebihi 2 MB."
        )

    image_array = np.frombuffer(
        image_bytes, dtype=np.uint8
    )

    image = cv2.imdecode(
        image_array, cv2.IMREAD_GRAYSCALE
    )

    if image is None:
        raise HTTPException(
            status_code=400,
            detail="Gambar tidak dapat dibaca."
        )

    detected_faces = face_detector.detectMultiScale(
        image,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40)
    )

    results = []

    for x, y, w, h in detected_faces:
        face_image = image[y:y + h, x:x + w]
        identity = recognize_face(face_image)

        results.append({
            "box": [
                int(x), int(y), int(w), int(h)
            ],
            "name": identity["name"] if identity else None,
            "nim": identity["nim"] if identity else None
        })

    return {"faces": results}


# =====================================================
# API REGISTRASI MAHASISWA
# =====================================================

@app.post("/api/register")
async def register_student(
    nim: str = Form(...),
    name: str = Form(...),
    file: UploadFile = File(...)
):
    global recognizer, student_labels

    nim = nim.strip()
    name = name.strip()

    if not nim or not name:
        raise HTTPException(
            status_code=400,
            detail="NIM dan nama wajib diisi."
        )

    if len(nim) > 50 or len(name) > 100:
        raise HTTPException(
            status_code=400,
            detail="NIM maksimal 50 karakter dan nama 100 karakter."
        )

    if file.content_type not in ("image/jpeg", "image/png"):
        raise HTTPException(
            status_code=400,
            detail="Foto harus JPEG atau PNG."
        )

    image_bytes = await file.read()

    if not image_bytes or len(image_bytes) > 2_000_000:
        raise HTTPException(
            status_code=400,
            detail="Foto kosong atau ukurannya melebihi 2 MB."
        )

    image_array = np.frombuffer(
        image_bytes, dtype=np.uint8
    )

    color_image = cv2.imdecode(
        image_array, cv2.IMREAD_COLOR
    )

    if color_image is None:
        raise HTTPException(
            status_code=400,
            detail="Foto tidak dapat dibaca."
        )

    gray_image = cv2.cvtColor(
        color_image, cv2.COLOR_BGR2GRAY
    )

    faces = face_detector.detectMultiScale(
        gray_image,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40)
    )

    if len(faces) == 0:
        raise HTTPException(
            status_code=400,
            detail="Tidak ada wajah terdeteksi pada foto."
        )

    if len(faces) > 1:
        raise HTTPException(
            status_code=400,
            detail="Pastikan hanya satu wajah terlihat."
        )

    safe_nim = "".join(
        char for char in nim
        if char.isalnum() or char in "-_"
    )

    if not safe_nim:
        raise HTTPException(
            status_code=400,
            detail="NIM tidak valid."
        )

    image_path = FACES_DIR / f"{safe_nim}.jpg"

    with get_connection() as connection:
        existing = connection.execute(
            "SELECT id FROM students WHERE nim = ?",
            (nim,)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="NIM sudah terdaftar."
            )

        if image_path.exists():
            raise HTTPException(
                status_code=409,
                detail="File foto untuk NIM ini sudah ada."
            )

        if not cv2.imwrite(str(image_path), color_image):
            raise HTTPException(
                status_code=500,
                detail="Foto gagal disimpan."
            )

        try:
            connection.execute(
                """
                INSERT INTO students (nim, name, face_image)
                VALUES (?, ?, ?)
                """,
                (nim, name, str(image_path))
            )
        except Exception:
            image_path.unlink(missing_ok=True)
            raise

    # Latih ulang model setelah mahasiswa berhasil didaftarkan.
    try:
        count = train_model()
    except Exception as error:
        print("Gagal melatih model:", error)

        raise HTTPException(
            status_code=500,
            detail=(
                "Mahasiswa tersimpan, tetapi model gagal dilatih. "
                "Periksa instalasi opencv-contrib-python."
            )
        )

    return {
        "message": (
            f"Mahasiswa {name} berhasil didaftarkan. "
            f"Model dilatih dengan {count} foto mahasiswa."
        ),
        "nim": nim,
        "name": name
    }