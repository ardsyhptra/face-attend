import { useEffect, useRef, useState } from "react";

function AttendanceCamera({ onAttendanceSaved }) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const overlayRef = useRef(null);
  const busyRef = useRef(false);
  const attendanceSentRef = useRef(new Set());

  const [cameraOn, setCameraOn] = useState(false);
  const [status, setStatus] = useState("Kamera belum dinyalakan");
  const [faces, setFaces] = useState([]);
  const [error, setError] = useState("");
  const [backendOnline, setBackendOnline] = useState(null);
  const [attendanceMessage, setAttendanceMessage] = useState("");

  useEffect(() => {
    let cancelled = false;
    let stream;
    let interval;

    async function startCamera() {
      try {
        setError("");
        setAttendanceMessage("");
        setFaces([]);
        attendanceSentRef.current.clear();
        setStatus("Meminta izin kamera...");

        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 } },
          audio: false,
        });

        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
        if (cancelled) return;

        setCameraOn(true);
        setStatus("Kamera aktif · Menghubungkan pengenalan wajah");

        interval = setInterval(async () => {
          if (busyRef.current) return;
          const video = videoRef.current;
          const canvas = canvasRef.current;
          const overlay = overlayRef.current;
          if (!video || !canvas || !overlay || video.readyState < 2 || !video.videoWidth) return;

          busyRef.current = true;
          try {
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            const context = canvas.getContext("2d");
            context.drawImage(video, 0, 0, canvas.width, canvas.height);
            const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
            if (!blob) throw new Error("Gagal mengambil gambar kamera.");

            const formData = new FormData();
            formData.append("file", blob, "camera.jpg");
            const response = await fetch("/api/detect", { method: "POST", body: formData });
            if (!response.ok) throw new Error(`API mengembalikan HTTP ${response.status}`);

            const data = await response.json();
            const detectedFaces = Array.isArray(data.faces) ? data.faces : [];
            setBackendOnline(true);
            setFaces(detectedFaces);
            setStatus(detectedFaces.length ? `${detectedFaces.length} wajah terdeteksi` : "Kamera aktif · Belum ada wajah terdeteksi");

            overlay.width = canvas.width;
            overlay.height = canvas.height;
            const draw = overlay.getContext("2d");
            draw.clearRect(0, 0, overlay.width, overlay.height);
            draw.lineWidth = Math.max(2, canvas.width / 320);
            draw.font = `${Math.max(14, canvas.width / 35)}px Arial`;

            for (const face of detectedFaces) {
              if (Array.isArray(face.box) && face.box.length >= 4) {
                const [x, y, w, h] = face.box;
                draw.strokeStyle = "#35e0c1";
                draw.strokeRect(x, y, w, h);
                const label = face.name || "Belum dikenali";
                draw.fillStyle = "#123c3b";
                draw.fillRect(x, Math.max(0, y - 28), Math.max(w, 120), 26);
                draw.fillStyle = "#ffffff";
                draw.fillText(label, x + 5, Math.max(18, y - 9));
              }

              // Catat otomatis satu kali per NIM pada sesi kamera ini.
              if (face.name && face.nim && !attendanceSentRef.current.has(face.nim)) {
                attendanceSentRef.current.add(face.nim);
                try {
                  const attendanceForm = new FormData();
                  attendanceForm.append("nim", face.nim);
                  const attendanceResponse = await fetch("/api/attendance", {
                    method: "POST",
                    body: attendanceForm,
                  });
                  const attendanceData = await attendanceResponse.json();
                  if (!attendanceResponse.ok) throw new Error(attendanceData.detail || "Absensi gagal disimpan.");
                  setAttendanceMessage(`${attendanceData.student.name}: ${attendanceData.message}`);
                  if (attendanceData.recorded && onAttendanceSaved) onAttendanceSaved();
                } catch (attendanceError) {
                  attendanceSentRef.current.delete(face.nim);
                  setError(attendanceError.message || "Gagal menyimpan absensi.");
                }
              }
            }
          } catch (err) {
            setBackendOnline(false);
            setStatus("Gagal menghubungi API pengenalan wajah");
            setError(err.message);
          } finally {
            busyRef.current = false;
          }
        }, 1200);
      } catch (err) {
        setError(err.name === "NotAllowedError"
          ? "Izin kamera ditolak. Izinkan akses kamera di browser."
          : err.message || "Kamera tidak dapat dibuka.");
        setStatus("Kamera belum aktif");
      }
    }

    if (cameraOn) startCamera();
    return () => {
      cancelled = true;
      clearInterval(interval);
      if (stream) stream.getTracks().forEach((track) => track.stop());
      if (videoRef.current) videoRef.current.srcObject = null;
      if (overlayRef.current) {
        const context = overlayRef.current.getContext("2d");
        context?.clearRect(0, 0, overlayRef.current.width, overlayRef.current.height);
      }
      busyRef.current = false;
    };
  }, [cameraOn, onAttendanceSaved]);

  return (
    <div className="camera-module">
      <div className="camera-status-row">
        <span className={`status-pill ${cameraOn ? "is-active" : ""}`}><span className="status-dot" />{cameraOn ? "KAMERA AKTIF" : "KAMERA NONAKTIF"}</span>
        <span className="backend-status">API: {backendOnline === null ? "Belum diperiksa" : backendOnline ? "Terhubung" : "Bermasalah"}</span>
      </div>
      <div className="camera-view">
        <video ref={videoRef} autoPlay muted playsInline aria-label="Pratinjau kamera" />
        <canvas ref={overlayRef} className="camera-overlay" />
        {!cameraOn && <div className="camera-off-message"><span className="large-camera-icon">◉</span><p>Kamera belum dinyalakan</p></div>}
      </div>
      <canvas ref={canvasRef} className="hidden-canvas" />
      <p className="camera-message">{status}</p>
      {attendanceMessage && <p className="attendance-feedback">✓ {attendanceMessage}</p>}
      {error && <p className="camera-error">{error}</p>}
      <div className="camera-actions">
        <button className="primary-button" onClick={() => { setError(""); setBackendOnline(null); setCameraOn(true); }} disabled={cameraOn}>Nyalakan Kamera</button>
        <button className="secondary-button" onClick={() => { setCameraOn(false); setFaces([]); setStatus("Kamera dimatikan"); setBackendOnline(null); setError(""); setAttendanceMessage(""); }} disabled={!cameraOn}>Matikan Kamera</button>
      </div>
      <div className="face-results">
        <h4>Hasil Pengenalan</h4>
        {!faces.length ? <p className="muted">Belum ada hasil pengenalan wajah.</p> : faces.map((face, index) => (
          <div className="face-result-item" key={`${face.nim || "face"}-${index}`}>
            <div><strong>{face.name || "Belum dikenali"}</strong><p>NIM: {face.nim || "Tidak tersedia"}</p></div>
            <span className="outline-tag">{face.name && face.nim ? "TERIDENTIFIKASI" : "TIDAK DIKENALI"}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
export default AttendanceCamera;
