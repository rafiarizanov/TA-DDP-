"""
Manajemen Database SQLite untuk CampusFind.

Menggunakan modul bawaan Python (`sqlite3`) sehingga tidak butuh instalasi
server database terpisah (seperti MySQL/PostgreSQL).
"""

import os
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

from app.config import Config
from app.services import QRService


def get_connection() -> sqlite3.Connection:
    """Membuka koneksi ke database SQLite dengan hasil baris berbentuk dict-like (Row)."""
    os.makedirs(os.path.dirname(Config.DATABASE_PATH), exist_ok=True)
    conn = sqlite3.connect(Config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Membuat tabel-tabel database jika belum ada, lalu mengisi data contoh awal."""
    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(Config.QR_FOLDER, exist_ok=True)

    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                nim TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'mahasiswa',
                points INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_type TEXT NOT NULL CHECK(report_type IN ('lost', 'found')),
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                building TEXT NOT NULL,
                location_detail TEXT,
                event_date TEXT NOT NULL,
                description TEXT NOT NULL,
                image_filename TEXT,
                handover_mode TEXT NOT NULL DEFAULT 'peer',
                dropoff_point TEXT,
                locker_code TEXT,
                secret_question TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                reporter_id INTEGER NOT NULL,
                qr_tag_code TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (reporter_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                claimer_id INTEGER NOT NULL,
                secret_answer TEXT NOT NULL,
                proof_note TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                admin_note TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                reviewed_at TEXT,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
                FOREIGN KEY (claimer_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS qr_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                owner_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                notes TEXT,
                qr_filename TEXT,
                is_lost INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        seed_sample_data(conn)
    finally:
        conn.close()


def seed_sample_data(conn: sqlite3.Connection) -> None:
    """
    Mengisi data contoh realistis 1 kampus jika database masih kosong.
    Tujuannya agar saat pertama kali dijalankan / didemokan ke dosen,
    katalog, Auto-Match, Pos Satpam, Statistik, dan QR Code langsung terlihat hidup.
    """
    existing = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing > 0:
        return

    now = datetime.now()
    fmt = "%Y-%m-%d %H:%M:%S"
    date_fmt = "%Y-%m-%d"

    # 1. Buat akun demo (1 Admin/Satpam + 3 Mahasiswa)
    users_seed = [
        (
            "Pak Budi Santoso (Pos Satpam)",
            "STF-001",
            "admin@kampus.ac.id",
            "0812-3456-7800",
            generate_password_hash("admin123"),
            "admin",
            60,
        ),
        (
            "Rina Maharani",
            "2401001",
            "rina@kampus.ac.id",
            "0813-2211-4455",
            generate_password_hash("mahasiswa123"),
            "mahasiswa",
            45,
        ),
        (
            "Dimas Pratama",
            "2401002",
            "dimas@kampus.ac.id",
            "0857-9988-1122",
            generate_password_hash("mahasiswa123"),
            "mahasiswa",
            30,
        ),
        (
            "Alya Putri",
            "2401003",
            "alya@kampus.ac.id",
            "0821-7766-3344",
            generate_password_hash("mahasiswa123"),
            "mahasiswa",
            15,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO users (name, nim, email, phone, password_hash, role, points)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        users_seed,
    )
    conn.commit()

    # Ambil ID user yang baru dibuat
    uid = {
        r["nim"]: r["id"]
        for r in conn.execute("SELECT id, nim FROM users").fetchall()
    }

    # 2. Buat laporan contoh (termasuk pasangan yang cocok untuk demo Auto-Match!)
    items_seed = [
        # Pasangan Auto-Match #1: Tumbler Biru di Perpustakaan
        (
            "lost",
            "Tumbler Stainless Biru Navy 600ml",
            "Tumbler & Perlengkapan Makan",
            "Perpustakaan Pusat",
            "Meja baca lantai 2 dekat rak buku komputer",
            (now - timedelta(days=1)).strftime(date_fmt),
            "Tertinggal saat mengerjakan tugas DDP kemarin sore. Warna biru navy doff, tutup hitam, ada sedikit goresan di bagian bawah.",
            None,
            "peer",
            None,
            None,
            None,
            "open",
            uid["2401002"],
            "CF-TMB201",
            (now - timedelta(hours=20)).strftime(fmt),
        ),
        (
            "found",
            "Ditemukan Tumbler Biru Tua di Meja Lantai 2",
            "Tumbler & Perlengkapan Makan",
            "Perpustakaan Pusat",
            "Meja baca lantai 2 sisi jendela",
            (now - timedelta(days=1)).strftime(date_fmt),
            "Tumbler stainless warna biru navy ditemukan tertinggal menjelang jam tutup perpus. Sudah dititipkan ke meja layanan Perpustakaan.",
            None,
            "dropoff",
            "Meja Layanan Perpustakaan",
            "Rak P-04",
            "Apa gambar stiker kecil yang menempel di dekat tutup tumbler?",
            "open",
            uid["2401001"],
            None,
            (now - timedelta(hours=18)).strftime(fmt),
        ),
        # Pasangan Auto-Match #2: Kunci Motor di Parkiran Utara
        (
            "lost",
            "Kunci Motor Honda Vario Gantungan Tali Merah",
            "Kunci & Kendaraan",
            "Parkiran Utara",
            "Barisan motor dekat gerbang keluar Fakultas Teknik",
            now.strftime(date_fmt),
            "Kunci motor Honda warna hitam dengan gantungan kain warna merah dan satu kunci gembok kecil jatuh di sekitar parkiran.",
            None,
            "peer",
            None,
            None,
            None,
            "open",
            uid["2401003"],
            None,
            (now - timedelta(hours=5)).strftime(fmt),
        ),
        (
            "found",
            "Kunci Motor Honda + Gantungan Merah",
            "Kunci & Kendaraan",
            "Parkiran Utara",
            "Area parkir dekat jalur keluar",
            now.strftime(date_fmt),
            "Ditemukan kunci motor Honda tergeletak di aspal parkiran utara. Saat ini diamankan di Pos Satpam Gerbang Utama.",
            None,
            "dropoff",
            "Pos Satpam Gerbang Utama",
            "Loker A-02",
            "Tulisan apa yang tercetak di gantungan tali warna merah tersebut?",
            "open",
            uid["STF-001"],
            None,
            (now - timedelta(hours=3)).strftime(fmt),
        ),
        # Barang mode Peer-to-Peer (Dipegang Penemu)
        (
            "found",
            "Charger Laptop USB-C 65W Warna Hitam",
            "Elektronik & Gadget",
            "Gedung Kuliah Utama (GKU)",
            "Ruang GKU-304 baris paling belakang",
            (now - timedelta(days=2)).strftime(date_fmt),
            "Charger USB-C masih tercolok di stopkontak setelah jam kuliah pukul 15.00. Saya simpan dulu biar aman, silakan ajukan klaim.",
            None,
            "peer",
            None,
            None,
            "Apa merek charger ini dan warna kabel pengikatnya?",
            "claimed",
            uid["2401001"],
            None,
            (now - timedelta(days=2)).strftime(fmt),
        ),
        # Barang Hilang KTM
        (
            "lost",
            "KTM & Kartu Akses Lab a.n. Dimas",
            "KTM & Kartu Identitas",
            "Kantin & Student Center",
            "Meja dekat stand minuman es teh",
            (now - timedelta(days=3)).strftime(date_fmt),
            "Lanyard warna biru kampus berisi KTM dan kartu parkir jatuh saat istirahat siang.",
            None,
            "peer",
            None,
            None,
            None,
            "open",
            uid["2401002"],
            None,
            (now - timedelta(days=3)).strftime(fmt),
        ),
        # Barang Sudah Dikembalikan (untuk Statistik & Pahlawan Kampus)
        (
            "found",
            "Kalkulator Scientific Casio fx-991EX",
            "Buku & Alat Tulis",
            "Fakultas Teknik & Informatika",
            "Lab Pemrograman Dasar 1",
            (now - timedelta(days=6)).strftime(date_fmt),
            "Tertinggal di meja komputer nomor 14 setelah praktikum. Sudah berhasil dikembalikan ke pemiliknya setelah verifikasi.",
            None,
            "dropoff",
            "Tata Usaha Fakultas",
            "Rak FT-01",
            "Inisial nama yang ditulis dengan spidol di tutup belakang kalkulator?",
            "returned",
            uid["2401001"],
            None,
            (now - timedelta(days=6)).strftime(fmt),
        ),
        # Barang Titipan Pos Satpam > 30 Hari (untuk demo peringatan masa simpan di Panel Admin)
        (
            "found",
            "Jaket Hoodie Abu-Abu Ukuran L",
            "Aksesoris & Pakaian",
            "Masjid Kampus",
            "Rak sepatu sisi timur",
            (now - timedelta(days=34)).strftime(date_fmt),
            "Jaket hoodie abu-abu tanpa pemilik ditemukan di dekat tempat wudhu. Belum diambil lebih dari 30 hari di Pos Satpam.",
            None,
            "dropoff",
            "Pos Satpam Gerbang Utama",
            "Rak C-11",
            "Apa logo kecil yang ada di bagian dada kiri jaket?",
            "open",
            uid["STF-001"],
            None,
            (now - timedelta(days=34)).strftime(fmt),
        ),
    ]

    conn.executemany(
        """
        INSERT INTO items (
            report_type, title, category, building, location_detail,
            event_date, description, image_filename, handover_mode,
            dropoff_point, locker_code, secret_question, status,
            reporter_id, qr_tag_code, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        items_seed,
    )
    conn.commit()

    # 3. Buat 1 contoh klaim menunggu verifikasi untuk Charger Laptop (item id 5)
    charger_row = conn.execute(
        "SELECT id FROM items WHERE title LIKE '%Charger Laptop%'"
    ).fetchone()
    if charger_row:
        conn.execute(
            """
            INSERT INTO claims (item_id, claimer_id, secret_answer, proof_note, status)
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (
                charger_row["id"],
                uid["2401003"],
                "Merek Lenovo 65W, kabel diikat dengan velcro warna merah",
                "Saya duduk di baris belakang GKU-304 saat kuliah Algoritma kemarin.",
            ),
        )

    # 4. Buat 2 contoh Stiker QR Preventif beserta gambar QR aslinya
    qr_samples = [
        (
            "CF-TMB201",
            uid["2401002"],
            "Tumbler Stainless Biru Navy",
            "Tumbler & Perlengkapan Makan",
            "Jika ditemukan, mohon titipkan ke Meja Perpustakaan atau lapor lewat CampusFind.",
            1,
        ),
        (
            "CF-LPT909",
            uid["2401001"],
            "Laptop Asus Vivobook Silver 14 inch",
            "Elektronik & Gadget",
            "Ada stiker logo Python di pojok kanan bawah.",
            0,
        ),
    ]

    for code, owner_id, item_name, category, notes, is_lost in qr_samples:
        qr_filename = f"qr_{code}.png"
        QRService.create_qr_image(f"CAMPUSFIND-TAG:{code}", qr_filename)
        conn.execute(
            """
            INSERT INTO qr_tags (code, owner_id, item_name, category, notes, qr_filename, is_lost)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (code, owner_id, item_name, category, notes, qr_filename, is_lost),
        )

    conn.commit()
