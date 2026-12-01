"""
Model Data OOP (Object-Oriented Programming) untuk CampusFind.

Setiap tabel di SQLite direpresentasikan sebagai class Python agar mudah dibaca,
diuji, dan dikembangkan saat revisi Tugas Akhir.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from app.config import Config


@dataclass
class User:
    """Merepresentasikan pengguna kampus (Mahasiswa atau Admin/Satpam)."""

    id: int
    name: str
    nim: str
    email: str
    phone: str
    role: str  # "mahasiswa" atau "admin"
    points: int = 0
    created_at: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def masked_phone(self) -> str:
        """Menyamarkan nomor HP untuk privasi sebelum klaim disetujui."""
        clean = self.phone.strip()
        if len(clean) <= 6:
            return "****"
        return f"{clean[:4]}-****-{clean[-3:]}"

    @classmethod
    def from_row(cls, row) -> Optional["User"]:
        if row is None:
            return None
        return cls(
            id=row["id"],
            name=row["name"],
            nim=row["nim"],
            email=row["email"],
            phone=row["phone"],
            role=row["role"],
            points=row["points"],
            created_at=row["created_at"],
        )


@dataclass
class ItemReport:
    """Merepresentasikan satu laporan barang Hilang (lost) atau Ditemukan (found)."""

    id: int
    report_type: str  # "lost" atau "found"
    title: str
    category: str
    building: str
    location_detail: str
    event_date: str
    description: str
    image_filename: Optional[str]
    handover_mode: str  # "peer" (pegang penemu) atau "dropoff" (titip pos satpam)
    dropoff_point: Optional[str]
    locker_code: Optional[str]
    secret_question: Optional[str]
    status: str  # "open", "claimed", "returned", "archived"
    reporter_id: int
    reporter_name: str = ""
    reporter_nim: str = ""
    reporter_phone: str = ""
    qr_tag_code: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""

    @property
    def is_lost(self) -> bool:
        return self.report_type == "lost"

    @property
    def is_found(self) -> bool:
        return self.report_type == "found"

    @property
    def is_dropoff(self) -> bool:
        return self.handover_mode == "dropoff"

    @property
    def type_label(self) -> str:
        return "HILANG" if self.is_lost else "DITEMUKAN"

    @property
    def status_label(self) -> str:
        if self.status == "open":
            return "Masih Dicari" if self.is_lost else "Menunggu Pemilik"
        return Config.STATUS_LABELS.get(self.status, self.status)

    @property
    def handover_label(self) -> str:
        if self.is_lost:
            return "Dicari oleh Pemilik"
        if self.is_dropoff:
            return f"Dititipkan di {self.dropoff_point or 'Pos Satpam'}"
        return "Dipegang Penemu (Janjian Langsung)"

    @property
    def days_stored(self) -> int:
        """Menghitung berapa hari sejak laporan dibuat."""
        if not self.created_at:
            return 0
        try:
            dt = datetime.strptime(self.created_at[:19], "%Y-%m-%d %H:%M:%S")
            return max(0, (datetime.now() - dt).days)
        except ValueError:
            return 0

    @property
    def is_storage_overdue(self) -> bool:
        """True jika barang titipan di pos sudah melewati batas simpan (30 hari)."""
        return (
            self.is_found
            and self.is_dropoff
            and self.status in ("open", "claimed")
            and self.days_stored >= Config.STORAGE_MAX_DAYS
        )

    @classmethod
    def from_row(cls, row) -> Optional["ItemReport"]:
        if row is None:
            return None
        keys = row.keys()
        return cls(
            id=row["id"],
            report_type=row["report_type"],
            title=row["title"],
            category=row["category"],
            building=row["building"],
            location_detail=row["location_detail"] or "",
            event_date=row["event_date"] or "",
            description=row["description"] or "",
            image_filename=row["image_filename"],
            handover_mode=row["handover_mode"] or "peer",
            dropoff_point=row["dropoff_point"],
            locker_code=row["locker_code"],
            secret_question=row["secret_question"],
            status=row["status"],
            reporter_id=row["reporter_id"],
            reporter_name=row["reporter_name"] if "reporter_name" in keys else "",
            reporter_nim=row["reporter_nim"] if "reporter_nim" in keys else "",
            reporter_phone=row["reporter_phone"] if "reporter_phone" in keys else "",
            qr_tag_code=row["qr_tag_code"],
            created_at=row["created_at"] or "",
            updated_at=row["updated_at"] or "",
        )


@dataclass
class ClaimRequest:
    """Merepresentasikan pengajuan klaim kepemilikan / info penemuan barang."""

    id: int
    item_id: int
    claimer_id: int
    secret_answer: str
    proof_note: str
    status: str  # "pending", "approved", "rejected"
    admin_note: str = ""
    created_at: str = ""
    reviewed_at: Optional[str] = None
    claimer_name: str = ""
    claimer_nim: str = ""
    claimer_phone: str = ""
    item_title: str = ""
    item_type: str = ""

    @property
    def status_label(self) -> str:
        mapping = {
            "pending": "Menunggu Verifikasi",
            "approved": "Disetujui (Kontak Terbuka)",
            "rejected": "Ditolak",
        }
        return mapping.get(self.status, self.status)

    @classmethod
    def from_row(cls, row) -> Optional["ClaimRequest"]:
        if row is None:
            return None
        keys = row.keys()
        return cls(
            id=row["id"],
            item_id=row["item_id"],
            claimer_id=row["claimer_id"],
            secret_answer=row["secret_answer"] or "",
            proof_note=row["proof_note"] or "",
            status=row["status"],
            admin_note=row["admin_note"] or "",
            created_at=row["created_at"] or "",
            reviewed_at=row["reviewed_at"],
            claimer_name=row["claimer_name"] if "claimer_name" in keys else "",
            claimer_nim=row["claimer_nim"] if "claimer_nim" in keys else "",
            claimer_phone=row["claimer_phone"] if "claimer_phone" in keys else "",
            item_title=row["item_title"] if "item_title" in keys else "",
            item_type=row["item_type"] if "item_type" in keys else "",
        )


@dataclass
class QRTag:
    """Merepresentasikan Stiker QR Preventif yang ditempel di barang milik mahasiswa."""

    id: int
    code: str
    owner_id: int
    item_name: str
    category: str
    notes: str
    qr_filename: str
    is_lost: bool = False
    created_at: str = ""
    owner_name: str = ""
    owner_nim: str = ""

    @classmethod
    def from_row(cls, row) -> Optional["QRTag"]:
        if row is None:
            return None
        keys = row.keys()
        return cls(
            id=row["id"],
            code=row["code"],
            owner_id=row["owner_id"],
            item_name=row["item_name"],
            category=row["category"],
            notes=row["notes"] or "",
            qr_filename=row["qr_filename"] or "",
            is_lost=bool(row["is_lost"]),
            created_at=row["created_at"] or "",
            owner_name=row["owner_name"] if "owner_name" in keys else "",
            owner_nim=row["owner_nim"] if "owner_nim" in keys else "",
        )
