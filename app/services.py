"""
Layanan Inti Aplikasi CampusFind:
1. AutoMatchService  -> Mencocokkan laporan Hilang vs Ditemukan secara otomatis.
2. QRService         -> Membuat gambar Stiker QR Code preventif (warna biru navy).
3. AnalyticsService  -> Menghitung statistik hotspot kampus & leaderboard Pahlawan Kampus.
4. FileService       -> Menangani upload foto & kompresi aman dengan Pillow.
5. ExportService     -> Mengekspor data laporan ke format CSV (siap dibuka di Excel).
"""

import csv
import difflib
import io
import os
import re
import secrets
import string
import uuid
from typing import Dict, List, Tuple

import qrcode
from PIL import Image
from werkzeug.utils import secure_filename

from app.config import Config
from app.models import ItemReport

# Kata umum bahasa Indonesia yang diabaikan saat menghitung kemiripan kata kunci
INDONESIAN_STOPWORDS = {
    "yang", "di", "ke", "dari", "dan", "atau", "dengan", "pada", "untuk",
    "ini", "itu", "ada", "sudah", "belum", "saya", "aku", "hilang", "ditemukan",
    "barang", "tolong", "mohon", "dekat", "sekitar", "dalam", "saat", "waktu",
    "kemarin", "tadi", "pagi", "siang", "sore", "malam", "warna", "ukuran",
}


class AutoMatchService:
    """Mesin pencocokan sederhana namun cerdas antara laporan Lost & Found."""

    @staticmethod
    def _tokenize(text: str) -> set:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
        tokens = [w for w in cleaned.split() if len(w) > 2 and w not in INDONESIAN_STOPWORDS]
        return set(tokens)

    @classmethod
    def calculate_similarity(cls, source: ItemReport, candidate: ItemReport) -> Tuple[int, List[str]]:
        """
        Menghitung skor kecocokan (0 - 100%) beserta alasan kecocokannya.
        Bobot:
        - Kategori sama         : 35 poin
        - Gedung sama           : 25 poin
        - Irisan kata kunci     : 25 poin
        - Kemiripan frasa judul : 15 poin
        """
        score = 0.0
        reasons: List[str] = []

        # 1. Kecocokan kategori
        if source.category == candidate.category:
            score += 35
            reasons.append("Kategori sama")

        # 2. Kecocokan gedung
        if source.building == candidate.building:
            score += 25
            reasons.append(f"Lokasi sama ({source.building})")

        # 3. Kemiripan kata kunci (judul + deskripsi + detail lokasi)
        src_text = f"{source.title} {source.description} {source.location_detail}"
        cand_text = f"{candidate.title} {candidate.description} {candidate.location_detail}"
        src_tokens = cls._tokenize(src_text)
        cand_tokens = cls._tokenize(cand_text)

        shared_keywords = sorted(src_tokens.intersection(cand_tokens))
        if shared_keywords and src_tokens and cand_tokens:
            overlap_ratio = len(shared_keywords) / min(len(src_tokens), len(cand_tokens))
            score += min(25.0, overlap_ratio * 25.0)
            preview = ", ".join(shared_keywords[:4])
            reasons.append(f"Kata kunci cocok: {preview}")

        # 4. Kemiripan urutan karakter pada judul
        title_ratio = difflib.SequenceMatcher(
            None, source.title.lower(), candidate.title.lower()
        ).ratio()
        if title_ratio >= 0.35:
            score += title_ratio * 15.0

        final_score = min(99, int(round(score)))
        return final_score, reasons

    @classmethod
    def find_matches(
        cls, conn, item: ItemReport, min_score: int = 35, limit: int = 4
    ) -> List[Dict]:
        """Mencari kandidat laporan lawan jenis (lost <-> found) yang paling mirip."""
        opposite_type = "found" if item.is_lost else "lost"
        rows = conn.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            WHERE i.report_type = ?
              AND i.status IN ('open', 'claimed')
              AND i.id != ?
            ORDER BY i.created_at DESC
            """,
            (opposite_type, item.id),
        ).fetchall()

        matches = []
        for row in rows:
            candidate = ItemReport.from_row(row)
            score, reasons = cls.calculate_similarity(item, candidate)
            if score >= min_score:
                matches.append(
                    {
                        "item": candidate,
                        "score": score,
                        "reasons": reasons,
                    }
                )

        matches.sort(key=lambda m: m["score"], reverse=True)
        return matches[:limit]


class QRService:
    """Membuat kode tag unik dan file PNG QR Code untuk Stiker QR Preventif."""

    @staticmethod
    def generate_tag_code() -> str:
        alphabet = string.ascii_uppercase + string.digits
        suffix = "".join(secrets.choice(alphabet) for _ in range(6))
        return f"CF-{suffix}"

    @staticmethod
    def create_qr_image(payload_text: str, filename: str) -> str:
        """Membuat gambar QR Code beraksen Biru Navy Kampus dan menyimpannya ke folder qr_codes."""
        os.makedirs(Config.QR_FOLDER, exist_ok=True)
        qr = qrcode.QRCode(
            version=2,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=3,
        )
        qr.add_data(payload_text)
        qr.make(fit=True)

        img = qr.make_image(fill_color="#0F2A5F", back_color="white")
        full_path = os.path.join(Config.QR_FOLDER, filename)
        img.save(full_path)
        return filename


class FileService:
    """Menangani validasi, penyimpanan, dan kompresi foto barang."""

    @staticmethod
    def allowed_file(filename: str) -> bool:
        return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS

    @classmethod
    def save_uploaded_image(cls, file_storage) -> str | None:
        if not file_storage or not file_storage.filename:
            return None
        if not cls.allowed_file(file_storage.filename):
            return None

        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        original = secure_filename(file_storage.filename)
        ext = original.rsplit(".", 1)[1].lower()
        new_name = f"item_{uuid.uuid4().hex[:12]}.{ext}"
        save_path = os.path.join(Config.UPLOAD_FOLDER, new_name)

        try:
            img = Image.open(file_storage.stream)
            if img.mode in ("RGBA", "P") and ext in ("jpg", "jpeg"):
                img = img.convert("RGB")
            img.thumbnail((1200, 1200))
            img.save(save_path, optimize=True, quality=85)
            return new_name
        except Exception:
            return None


class AnalyticsService:
    """Menghitung ringkasan statistik kampus, hotspot gedung, dan leaderboard."""

    @staticmethod
    def get_dashboard_stats(conn) -> Dict:
        total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        total_lost = conn.execute(
            "SELECT COUNT(*) FROM items WHERE report_type = 'lost'"
        ).fetchone()[0]
        total_found = conn.execute(
            "SELECT COUNT(*) FROM items WHERE report_type = 'found'"
        ).fetchone()[0]
        total_returned = conn.execute(
            "SELECT COUNT(*) FROM items WHERE status = 'returned'"
        ).fetchone()[0]
        active_open = conn.execute(
            "SELECT COUNT(*) FROM items WHERE status IN ('open', 'claimed')"
        ).fetchone()[0]
        dropoff_active = conn.execute(
            """
            SELECT COUNT(*) FROM items
            WHERE report_type = 'found'
              AND handover_mode = 'dropoff'
              AND status IN ('open', 'claimed')
            """
        ).fetchone()[0]
        pending_claims = conn.execute(
            "SELECT COUNT(*) FROM claims WHERE status = 'pending'"
        ).fetchone()[0]

        return_rate = int(round((total_returned / total) * 100)) if total > 0 else 0

        # Hotspot Gedung (Top 7 gedung paling sering terjadi laporan)
        building_rows = conn.execute(
            """
            SELECT
                building,
                COUNT(*) AS total_count,
                SUM(CASE WHEN report_type = 'lost' THEN 1 ELSE 0 END) AS lost_count,
                SUM(CASE WHEN report_type = 'found' THEN 1 ELSE 0 END) AS found_count
            FROM items
            GROUP BY building
            ORDER BY total_count DESC
            LIMIT 7
            """
        ).fetchall()

        max_building = max((r["total_count"] for r in building_rows), default=1)
        building_hotspots = [
            {
                "building": r["building"],
                "total": r["total_count"],
                "lost": r["lost_count"],
                "found": r["found_count"],
                "percent": int(round((r["total_count"] / max_building) * 100)),
            }
            for r in building_rows
        ]

        # Statistik Kategori Barang
        cat_rows = conn.execute(
            """
            SELECT category, COUNT(*) AS total_count
            FROM items
            GROUP BY category
            ORDER BY total_count DESC
            """
        ).fetchall()
        max_cat = max((r["total_count"] for r in cat_rows), default=1)
        category_stats = [
            {
                "category": r["category"],
                "total": r["total_count"],
                "percent": int(round((r["total_count"] / max_cat) * 100)),
            }
            for r in cat_rows
        ]

        # Leaderboard "Pahlawan Kampus" (pengguna dengan poin kejujuran tertinggi)
        hero_rows = conn.execute(
            """
            SELECT
                u.id, u.name, u.nim, u.points, u.role,
                COUNT(CASE WHEN i.report_type = 'found' THEN 1 END) AS found_reports,
                COUNT(CASE WHEN i.report_type = 'found' AND i.status = 'returned' THEN 1 END) AS returned_found
            FROM users u
            LEFT JOIN items i ON i.reporter_id = u.id
            WHERE u.points > 0 OR u.role = 'mahasiswa'
            GROUP BY u.id
            ORDER BY u.points DESC, returned_found DESC, found_reports DESC
            LIMIT 6
            """
        ).fetchall()

        heroes = [dict(r) for r in hero_rows]

        return {
            "total": total,
            "total_lost": total_lost,
            "total_found": total_found,
            "total_returned": total_returned,
            "active_open": active_open,
            "dropoff_active": dropoff_active,
            "pending_claims": pending_claims,
            "return_rate": return_rate,
            "building_hotspots": building_hotspots,
            "category_stats": category_stats,
            "heroes": heroes,
        }


class ExportService:
    """Mengekspor rekap laporan barang ke CSV (UTF-8 BOM agar rapi di Microsoft Excel)."""

    @staticmethod
    def export_items_csv(conn) -> str:
        rows = conn.execute(
            """
            SELECT
                i.id, i.report_type, i.title, i.category, i.building,
                i.location_detail, i.event_date, i.handover_mode,
                i.dropoff_point, i.locker_code, i.status,
                u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone,
                i.created_at
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            ORDER BY i.created_at DESC
            """
        ).fetchall()

        output = io.StringIO()
        output.write("\ufeff")  # BOM untuk Excel
        writer = csv.writer(output)
        writer.writerow(
            [
                "ID",
                "Tipe Laporan",
                "Nama Barang",
                "Kategori",
                "Gedung",
                "Detail Lokasi",
                "Tanggal Kejadian",
                "Mode Serah Terima",
                "Pos Penitipan",
                "Kode Loker/Rak",
                "Status",
                "Pelapor",
                "NIM/ID",
                "No. Kontak",
                "Waktu Lapor",
            ]
        )

        for r in rows:
            writer.writerow(
                [
                    r["id"],
                    "HILANG" if r["report_type"] == "lost" else "DITEMUKAN",
                    r["title"],
                    r["category"],
                    r["building"],
                    r["location_detail"] or "-",
                    r["event_date"] or "-",
                    "Titip Pos Kampus" if r["handover_mode"] == "dropoff" else "Pegang Penemu",
                    r["dropoff_point"] or "-",
                    r["locker_code"] or "-",
                    Config.STATUS_LABELS.get(r["status"], r["status"]),
                    r["reporter_name"],
                    r["reporter_nim"],
                    r["reporter_phone"],
                    r["created_at"],
                ]
            )

        return output.getvalue()
