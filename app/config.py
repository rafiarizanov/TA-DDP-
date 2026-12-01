"""
Konfigurasi Terpusat Aplikasi CampusFind (Lost & Found 1 Kampus).

Tips Revisi:
Jika dosen meminta mengganti nama kampus, menambah gedung, kategori barang,
atau lokasi Pos Satpam, cukup ubah daftar di file ini saja!
"""

import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_DIR = os.path.join(BASE_DIR, "app", "static", "uploads")
QR_DIR = os.path.join(BASE_DIR, "app", "static", "qr_codes")


class Config:
    """Pengaturan utama aplikasi Flask dan data master kampus."""

    APP_NAME = "CampusFind"
    CAMPUS_NAME = "Kampus Nusantara"
    CAMPUS_TAGLINE = "Sistem Informasi Lost & Found Terpadu 1 Kampus"

    SECRET_KEY = os.environ.get("CAMPUSFIND_SECRET_KEY", "campusfind-ta-ddp-merah-biru-2026")
    DATABASE_PATH = os.path.join(INSTANCE_DIR, "campusfind.db")

    UPLOAD_FOLDER = UPLOAD_DIR
    QR_FOLDER = QR_DIR
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # Maksimal upload foto 5 MB

    # Batas masa simpan barang di Pos Satpam sebelum muncul peringatan
    STORAGE_MAX_DAYS = 30

    # Daftar Kategori Barang Kampus
    CATEGORIES = [
        "KTM & Kartu Identitas",
        "Elektronik & Gadget",
        "Kunci & Kendaraan",
        "Tumbler & Perlengkapan Makan",
        "Dompet & Tas",
        "Buku & Alat Tulis",
        "Aksesoris & Pakaian",
        "Lainnya",
    ]

    # Daftar Gedung / Lokasi di 1 Kampus
    BUILDINGS = [
        "Gedung Kuliah Utama (GKU)",
        "Perpustakaan Pusat",
        "Fakultas Teknik & Informatika",
        "Fakultas Ekonomi & Bisnis",
        "Kantin & Student Center",
        "Masjid Kampus",
        "Parkiran Utara",
        "Parkiran Selatan",
        "Lapangan Olahraga / GOR",
        "Pos Satpam Gerbang Utama",
    ]

    # Titik Penitipan Resmi Kampus (Mode Terpusat / Drop-off)
    DROPOFF_POINTS = [
        "Pos Satpam Gerbang Utama",
        "Meja Layanan Perpustakaan",
        "Bagian Kemahasiswaan (BAAK)",
        "Sekretariat BEM / Student Center",
        "Tata Usaha Fakultas",
    ]

    # Label Status Laporan (untuk tampilan bahasa Indonesia)
    STATUS_LABELS = {
        "open": "Aktif / Belum Selesai",
        "claimed": "Proses Klaim",
        "returned": "Sudah Dikembalikan",
        "archived": "Diarsipkan",
    }
