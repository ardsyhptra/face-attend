import { useCallback, useEffect, useMemo, useState } from "react";
import "./App.css";
import AttendanceCamera from "./AttendanceCamera";

const menuItems = [
  { id: "dashboard", label: "Dashboard", icon: "▦" },
  { id: "attendance", label: "Absensi Wajah", icon: "◎" },
  { id: "students", label: "Data Mahasiswa", icon: "♙" },
  { id: "history", label: "Riwayat Absensi", icon: "▤" },
];

function formatDateTime(value) {
  if (!value) return "—";
  const parsed = new Date(value.replace(" ", "T"));
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [students, setStudents] = useState([]);
  const [records, setRecords] = useState([]);
  const [stats, setStats] = useState({ total_students: 0, attended_today: 0, latest: [] });
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState("");

  const pageTitles = {
    dashboard: "Dashboard",
    attendance: "Absensi Wajah",
    students: "Data Mahasiswa",
    history: "Riwayat Absensi",
  };

  const loadData = useCallback(async () => {
    setLoading(true);
    setApiError("");
    try {
      const [studentsRes, attendanceRes, statsRes] = await Promise.all([
        fetch("/api/students"),
        fetch("/api/attendance"),
        fetch("/api/stats"),
      ]);
      if (![studentsRes, attendanceRes, statsRes].every((res) => res.ok)) {
        throw new Error("API belum merespons dengan benar. Pastikan backend FastAPI aktif.");
      }
      const [studentsData, attendanceData, statsData] = await Promise.all([
        studentsRes.json(), attendanceRes.json(), statsRes.json(),
      ]);
      setStudents(studentsData.students || []);
      setRecords(attendanceData.records || []);
      setStats(statsData);
    } catch (err) {
      setApiError(err.message || "Tidak dapat mengambil data dari backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadData(); }, [loadData, activePage]);

  const filteredStudents = useMemo(() => {
    const q = search.trim().toLowerCase();
    return students.filter((student) =>
      `${student.name} ${student.nim}`.toLowerCase().includes(q)
    );
  }, [students, search]);

  const filteredRecords = useMemo(() => {
    const q = search.trim().toLowerCase();
    return records.filter((record) =>
      `${record.name} ${record.nim} ${record.attendance_date} ${record.attended_at}`
        .toLowerCase().includes(q)
    );
  }, [records, search]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">F</div>
          <div><h1>FaceAttend</h1><p>SMART ATTENDANCE</p></div>
        </div>
        <div className="nav-caption">MENU UTAMA</div>
        <nav className="navigation">
          {menuItems.map((item) => (
            <button key={item.id}
              className={`nav-item ${activePage === item.id ? "active" : ""}`}
              onClick={() => { setActivePage(item.id); setSearch(""); }}>
              <span className="nav-icon">{item.icon}</span><span>{item.label}</span>
              {activePage === item.id && <span className="active-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="system-indicator">
            <span className={`status-dot ${apiError ? "offline-dot" : ""}`} />
            <div><strong>Face Engine</strong><p>{apiError ? "Backend bermasalah" : "API terhubung jika data termuat"}</p></div>
          </div>
          <p className="sidebar-version">FACEATTEND UI · V1.1</p>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div><p className="breadcrumb">FACEATTEND / OVERVIEW</p><h2>{pageTitles[activePage]}</h2></div>
          <div className="topbar-right">
            <span className="environment-label"><span className="status-dot" /> DEVELOPMENT</span>
            <div className="avatar">A</div>
          </div>
        </header>

        {apiError && <div className="api-alert"><span>ⓘ</span><span>{apiError}</span><button onClick={loadData}>Coba lagi</button></div>}

        {activePage === "dashboard" && (
          <section className="page-content">
            <div className="welcome-section">
              <div><p className="eyebrow">FACE RECOGNITION SYSTEM</p>
                <h3>Selamat datang di FaceAttend<span>.</span></h3>
                <p className="muted">Kelola kehadiran mahasiswa melalui sistem pengenalan wajah.</p>
              </div>
              <button className="primary-button" onClick={() => setActivePage("attendance")}><span>◎</span> Mulai Absensi</button>
            </div>
            <div className="stats-grid">
              <StatCard icon="♙" label="Total Mahasiswa" value={loading ? "…" : stats.total_students ?? 0} note="Data dari database SQLite" />
              <StatCard icon="✓" label="Hadir Hari Ini" value={loading ? "…" : stats.attended_today ?? 0} note="Absensi tercatat hari ini" />
              <StatCard icon="◷" label="Riwayat Tersimpan" value={records.length} note="Jumlah catatan yang dimuat" />
              <StatCard icon="◎" label="Pengenalan Wajah" value="Siap diuji" note="Nyalakan kamera di halaman absensi" />
            </div>
            <div className="dashboard-grid">
              <div className="panel camera-panel">
                <div className="panel-heading"><div><h4>Absensi Wajah</h4><p>Mulai sesi pengenalan wajah</p></div><span className="outline-tag">LIVE MODULE</span></div>
                <div className="camera-placeholder"><div className="scan-frame"><span className="corner top-left" /><span className="corner top-right" /><span className="corner bottom-left" /><span className="corner bottom-right" /><div className="face-symbol">◎</div><div className="scan-line" /></div><h5>Kamera siap digunakan</h5><p>Buka halaman absensi untuk melanjutkan.</p></div>
                <button className="secondary-button full-button" onClick={() => setActivePage("attendance")}>Buka Modul Kamera <span>→</span></button>
              </div>
              <div className="panel activity-panel">
                <div className="panel-heading"><div><h4>Aktivitas Terbaru</h4><p>Catatan absensi terbaru</p></div><span className="live-tag"><span className="status-dot" /> DATABASE</span></div>
                {stats.latest?.length ? <div className="activity-list">{stats.latest.map((item, i) => <Activity key={`${item.name}-${i}`} icon="✓" title={item.name} detail="Absensi tercatat" time={formatDateTime(item.attended_at)} />)}</div> : <div className="empty-state compact"><h4>Belum ada aktivitas</h4><p>Riwayat akan muncul setelah wajah mahasiswa dikenali.</p></div>}
                <button className="secondary-button full-button" onClick={() => setActivePage("history")}>Lihat Semua Riwayat →</button>
              </div>
            </div>
          </section>
        )}

        {activePage === "attendance" && (
          <section className="page-content">
            <div className="page-intro"><p className="eyebrow">LIVE RECOGNITION</p><h3>Absensi Wajah</h3><p className="muted">Aktifkan kamera untuk mengenali mahasiswa dan mencatat kehadirannya.</p></div>
            <div className="panel"><div className="panel-heading"><div><h4>Live Camera</h4><p>Face recognition engine</p></div><span className="outline-tag">LIVE MODULE</span></div><AttendanceCamera onAttendanceSaved={loadData} /></div>
          </section>
        )}

        {activePage === "students" && (
          <section className="page-content">
            <div className="page-intro"><p className="eyebrow">STUDENT MANAGEMENT</p><h3>Data Mahasiswa</h3><p className="muted">Daftar mahasiswa yang tersimpan di database FaceAttend.</p></div>
            <div className="panel data-panel">
              <div className="data-toolbar"><div><h4>Daftar Mahasiswa</h4><p>{students.length} mahasiswa terdaftar</p></div><div className="toolbar-actions"><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Cari nama atau NIM…" aria-label="Cari mahasiswa" /><button className="secondary-button" onClick={loadData}>↻ Muat ulang</button></div></div>
              {loading ? <p className="muted">Memuat data…</p> : <div className="table-wrap"><table><thead><tr><th>No.</th><th>NIM</th><th>Nama Mahasiswa</th><th>Terdaftar</th></tr></thead><tbody>
                {filteredStudents.map((student, index) => <tr key={student.id}><td>{index + 1}</td><td><span className="table-id">{student.nim}</span></td><td className="student-name">{student.name}</td><td>{formatDateTime(student.created_at)}</td></tr>)}
                {!filteredStudents.length && <tr><td colSpan="4" className="table-empty">{students.length ? "Data yang dicari tidak ditemukan." : "Belum ada data mahasiswa. Daftarkan mahasiswa melalui modul backend yang tersedia."}</td></tr>}
              </tbody></table></div>}
            </div>
          </section>
        )}

        {activePage === "history" && (
          <section className="page-content">
            <div className="page-intro"><p className="eyebrow">ATTENDANCE RECORDS</p><h3>Riwayat Absensi</h3><p className="muted">Catatan kehadiran yang berhasil disimpan, terbaru di bagian atas.</p></div>
            <div className="panel data-panel">
              <div className="data-toolbar"><div><h4>Semua Riwayat</h4><p>{records.length} catatan absensi</p></div><div className="toolbar-actions"><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Cari nama, NIM, tanggal…" aria-label="Cari riwayat absensi" /><button className="secondary-button" onClick={loadData}>↻ Muat ulang</button></div></div>
              {loading ? <p className="muted">Memuat riwayat…</p> : <div className="table-wrap"><table><thead><tr><th>No.</th><th>NIM</th><th>Nama Mahasiswa</th><th>Tanggal</th><th>Waktu</th><th>Status</th></tr></thead><tbody>
                {filteredRecords.map((record, index) => <tr key={record.id}><td>{index + 1}</td><td><span className="table-id">{record.nim}</span></td><td className="student-name">{record.name}</td><td>{record.attendance_date}</td><td>{record.attended_at?.split(" ")[1] || "—"}</td><td><span className="attendance-status">HADIR</span></td></tr>)}
                {!filteredRecords.length && <tr><td colSpan="6" className="table-empty">{records.length ? "Riwayat yang dicari tidak ditemukan." : "Belum ada absensi tercatat. Nyalakan kamera dan arahkan ke wajah mahasiswa yang sudah terdaftar."}</td></tr>}
              </tbody></table></div>}
            </div>
          </section>
        )}
        <footer className="footer"><span>© 2026 FaceAttend</span><span>Facial Recognition Attendance System</span></footer>
      </main>
    </div>
  );
}

function StatCard({ icon, label, value, note }) {
  return <div className="stat-card"><div className="stat-card-top"><span className="stat-icon">{icon}</span><span className="stat-decoration">↗</span></div><p className="stat-label">{label}</p><h4 className="stat-value">{value}</h4><p className="stat-note">{note}</p></div>;
}
function Activity({ icon, title, detail, time }) {
  return <div className="activity-item"><div className="activity-icon">{icon}</div><div className="activity-copy"><strong>{title}</strong><p>{detail}</p></div><span className="activity-time">{time}</span></div>;
}
export default App;
