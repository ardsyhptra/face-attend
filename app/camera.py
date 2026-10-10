
import cv2

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    print("Webcam tidak dapat dibuka.")
    raise SystemExit

print("Webcam aktif. Tekan Q untuk keluar.")

while True:
    success, frame = camera.read()

    if not success:
        print("Gagal mengambil gambar.")
        break

    cv2.imshow("FaceAttend - Webcam Test", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
cv2.destroyAllWindows()