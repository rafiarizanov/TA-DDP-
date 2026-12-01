"""
Rute / Endpoint Web Aplikasi CampusFind (Flask Blueprint).

Semua alur halaman disusun per bagian agar mudah dicari saat revisi:
1. Beranda & Katalog Pencarian
2. Autentikasi (Login, Registrasi, Logout)
3. Laporan Barang (Buat, Detail, Auto-Match, Update Status, Poster)
4. Sistem Klaim & Pertanyaan Verifikasi
5. Pusat Stiker QR Preventif & Halaman Scan Tag
6. Dashboard Statistik & Pahlawan Kampus
7. Aktivitas Saya & Panel Admin / Pos Satpam (+ Export CSV)
"""

from datetime import datetime
from functools import wraps

from flask import (
    Blueprint,
    Response,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from app.config import Config
from app.database import get_connection
from app.models import ClaimRequest, ItemReport, QRTag
from app.services import (
    AnalyticsService,
    AutoMatchService,
    ExportService,
    FileService,
    QRService,
)

bp = Blueprint("main", __name__)


# ============================================================================
# DECORATOR AKSES (Login & Admin)
# ============================================================================

def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Silakan login terlebih dahulu untuk mengakses halaman tersebut.", "warning")
            return redirect(url_for("main.login", next=request.full_path))
        return view_func(*args, **kwargs)

    return wrapped


def admin_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Silakan login sebagai Admin / Petugas Pos Satpam.", "warning")
            return redirect(url_for("main.login", next=request.full_path))
        if not g.user.is_admin:
            flash("Akses ditolak. Halaman ini khusus Admin / Petugas Pos Satpam.", "danger")
            return redirect(url_for("main.index"))
        return view_func(*args, **kwargs)

    return wrapped


# ============================================================================
# 1. BERANDA & KATALOG BARANG
# ============================================================================

@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    report_type = request.args.get("type", "").strip()
    category = request.args.get("category", "").strip()
    building = request.args.get("building", "").strip()
    status = request.args.get("status", "").strip()
    handover = request.args.get("handover", "").strip()

    query = """
        SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
        FROM items i
        JOIN users u ON u.id = i.reporter_id
        WHERE 1=1
    """
    params = []

    if q:
        query += " AND (i.title LIKE ? OR i.description LIKE ? OR i.location_detail LIKE ? OR i.building LIKE ?)"
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q, like_q])
    if report_type in ("lost", "found"):
        query += " AND i.report_type = ?"
        params.append(report_type)
    if category:
        query += " AND i.category = ?"
        params.append(category)
    if building:
        query += " AND i.building = ?"
        params.append(building)
    if status in ("open", "claimed", "returned", "archived"):
        query += " AND i.status = ?"
        params.append(status)
    else:
        # Secara default sembunyikan arsip agar katalog tetap bersih
        query += " AND i.status != 'archived'"
    if handover in ("peer", "dropoff"):
        query += " AND i.handover_mode = ?"
        params.append(handover)

    query += " ORDER BY CASE WHEN i.status = 'open' THEN 0 WHEN i.status = 'claimed' THEN 1 ELSE 2 END, i.created_at DESC"

    conn = get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        items = [ItemReport.from_row(r) for r in rows]
        stats = AnalyticsService.get_dashboard_stats(conn)
    finally:
        conn.close()

    return render_template(
        "index.html",
        items=items,
        stats=stats,
        filters={
            "q": q,
            "type": report_type,
            "category": category,
            "building": building,
            "status": status,
            "handover": handover,
        },
    )


# ============================================================================
# 2. AUTENTIKASI (LOGIN, REGISTRASI, LOGOUT)
# ============================================================================

@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("main.index"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = ? OR LOWER(nim) = ?",
                (identifier, identifier),
            ).fetchone()
        finally:
            conn.close()

        if row and check_password_hash(row["password_hash"], password):
            session["user_id"] = row["id"]
            flash(f"Selamat datang kembali, {row['name']}!", "success")
            next_url = request.args.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(url_for("main.index"))

        flash("Email/NIM atau kata sandi salah. Silakan coba lagi.", "danger")

    return render_template("auth.html", mode="login")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("main.index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        nim = request.form.get("nim", "").strip().upper()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not all([name, nim, email, phone, password]):
            flash("Semua kolom wajib diisi.", "danger")
            return render_template("auth.html", mode="register")

        if "@" not in email:
            flash("Format email tidak valid.", "danger")
            return render_template("auth.html", mode="register")

        if len(password) < 6:
            flash("Kata sandi minimal 6 karakter.", "danger")
            return render_template("auth.html", mode="register")

        conn = get_connection()
        try:
            exists = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = ? OR UPPER(nim) = ?",
                (email, nim),
            ).fetchone()
            if exists:
                flash("Email atau NIM sudah terdaftar. Silakan login.", "warning")
                return render_template("auth.html", mode="register")

            cur = conn.execute(
                """
                INSERT INTO users (name, nim, email, phone, password_hash, role, points)
                VALUES (?, ?, ?, ?, ?, 'mahasiswa', 0)
                """,
                (name, nim, email, phone, generate_password_hash(password)),
            )
            conn.commit()
            session["user_id"] = cur.lastrowid
            flash("Registrasi berhasil! Akun kampus Anda sudah aktif.", "success")
            return redirect(url_for("main.index"))
        finally:
            conn.close()

    return render_template("auth.html", mode="register")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Anda telah keluar dari akun.", "info")
    return redirect(url_for("main.index"))


# ============================================================================
# 3. LAPORAN BARANG (BUAT, DETAIL, AUTO-MATCH, UPDATE STATUS, POSTER)
# ============================================================================

@bp.route("/lapor", methods=["GET", "POST"])
@login_required
def create_report():
    preset_type = request.args.get("type", "lost")
    if preset_type not in ("lost", "found"):
        preset_type = "lost"
    preset_qr = request.args.get("qr_tag", "").strip().upper()
    prefill_tag = None

    if preset_qr:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM qr_tags WHERE code = ?", (preset_qr,)).fetchone()
            prefill_tag = QRTag.from_row(row)
        finally:
            conn.close()

    if request.method == "POST":
        report_type = request.form.get("report_type", "lost")
        if report_type not in ("lost", "found"):
            report_type = "lost"

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        building = request.form.get("building", "").strip()
        location_detail = request.form.get("location_detail", "").strip()
        event_date = request.form.get("event_date", "").strip() or datetime.now().strftime("%Y-%m-%d")
        description = request.form.get("description", "").strip()
        qr_tag_code = request.form.get("qr_tag_code", "").strip().upper() or None

        # Mode serah terima & pertanyaan verifikasi khusus laporan barang ditemukan
        if report_type == "found":
            handover_mode = request.form.get("handover_mode", "peer")
            if handover_mode not in ("peer", "dropoff"):
                handover_mode = "peer"
            dropoff_point = request.form.get("dropoff_point", "").strip() if handover_mode == "dropoff" else None
            locker_code = request.form.get("locker_code", "").strip().upper() if handover_mode == "dropoff" else None
            secret_question = request.form.get("secret_question", "").strip() or None
        else:
            handover_mode = "peer"
            dropoff_point = None
            locker_code = None
            secret_question = None

        if not all([title, category, building, description]):
            flash("Judul barang, kategori, gedung, dan deskripsi wajib diisi.", "danger")
            return render_template(
                "report.html",
                preset_type=report_type,
                prefill_tag=prefill_tag,
                today=datetime.now().strftime("%Y-%m-%d"),
            )

        # Simpan foto jika ada
        image_file = request.files.get("photo")
        image_filename = None
        if image_file and image_file.filename:
            image_filename = FileService.save_uploaded_image(image_file)
            if image_filename is None:
                flash("Format foto tidak didukung (gunakan JPG, PNG, atau WEBP).", "warning")
                return render_template(
                    "report.html",
                    preset_type=report_type,
                    prefill_tag=prefill_tag,
                    today=datetime.now().strftime("%Y-%m-%d"),
                )

        conn = get_connection()
        try:
            cur = conn.execute(
                """
                INSERT INTO items (
                    report_type, title, category, building, location_detail,
                    event_date, description, image_filename, handover_mode,
                    dropoff_point, locker_code, secret_question, status,
                    reporter_id, qr_tag_code
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    report_type,
                    title,
                    category,
                    building,
                    location_detail,
                    event_date,
                    description,
                    image_filename,
                    handover_mode,
                    dropoff_point,
                    locker_code,
                    secret_question,
                    g.user.id,
                    qr_tag_code,
                ),
            )
            new_item_id = cur.lastrowid

            # Apresiasi +10 poin kejujuran saat melaporkan barang temuan
            if report_type == "found":
                conn.execute("UPDATE users SET points = points + 10 WHERE id = ?", (g.user.id,))

            conn.commit()
        finally:
            conn.close()

        if report_type == "found":
            flash("Laporan barang ditemukan berhasil dibuat! (+10 Poin Pahlawan Kampus)", "success")
        else:
            flash("Laporan barang hilang berhasil dipublikasikan. Cek hasil Auto-Match di bawah!", "success")

        return redirect(url_for("main.item_detail", item_id=new_item_id, created=1))

    return render_template(
        "report.html",
        preset_type=preset_type,
        prefill_tag=prefill_tag,
        today=datetime.now().strftime("%Y-%m-%d"),
    )


@bp.route("/barang/<int:item_id>")
def item_detail(item_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()

        if row is None:
            flash("Laporan barang tidak ditemukan.", "danger")
            return redirect(url_for("main.index"))

        item = ItemReport.from_row(row)
        matches = AutoMatchService.find_matches(conn, item)

        claim_rows = conn.execute(
            """
            SELECT c.*, u.name AS claimer_name, u.nim AS claimer_nim, u.phone AS claimer_phone
            FROM claims c
            JOIN users u ON u.id = c.claimer_id
            WHERE c.item_id = ?
            ORDER BY c.created_at DESC
            """,
            (item_id,),
        ).fetchall()
        all_claims = [ClaimRequest.from_row(r) for r in claim_rows]
    finally:
        conn.close()

    is_owner_or_admin = bool(g.user and (g.user.id == item.reporter_id or g.user.is_admin))

    # Tentukan klaim milik user saat ini (jika ada) & apakah kontak pelapor boleh dibuka
    my_claim = None
    if g.user:
        for c in all_claims:
            if c.claimer_id == g.user.id:
                my_claim = c
                break

    can_see_contact = is_owner_or_admin or (my_claim is not None and my_claim.status == "approved") or item.is_lost
    visible_claims = all_claims if is_owner_or_admin else ([my_claim] if my_claim else [])

    # Samarkan nomor HP untuk privasi bila belum berhak melihat kontak
    masked_phone = (
        f"{item.reporter_phone[:4]}-****-{item.reporter_phone[-3:]}"
        if len(item.reporter_phone) > 6
        else "****"
    )

    return render_template(
        "detail.html",
        item=item,
        matches=matches,
        claims=visible_claims,
        my_claim=my_claim,
        is_owner_or_admin=is_owner_or_admin,
        can_see_contact=can_see_contact,
        masked_phone=masked_phone,
        just_created=request.args.get("created") == "1",
    )


@bp.route("/barang/<int:item_id>/poster")
def item_poster(item_id: int):
    """Halaman Poster 'Dicari / Ditemukan' & Bukti Serah Terima siap cetak / screenshot."""
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        flash("Laporan barang tidak ditemukan.", "danger")
        return redirect(url_for("main.index"))

    item = ItemReport.from_row(row)
    detail_url = url_for("main.item_detail", item_id=item.id, _external=True)
    poster_qr = f"poster_item_{item.id}.png"
    QRService.create_qr_image(detail_url, poster_qr)

    return render_template("poster.html", item=item, poster_qr=poster_qr, detail_url=detail_url)


@bp.route("/barang/<int:item_id>/status", methods=["POST"])
@login_required
def update_item_status(item_id: int):
    new_status = request.form.get("status", "").strip()
    dropoff_point = request.form.get("dropoff_point", "").strip()
    locker_code = request.form.get("locker_code", "").strip().upper()

    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            flash("Barang tidak ditemukan.", "danger")
            return redirect(url_for("main.index"))

        if row["reporter_id"] != g.user.id and not g.user.is_admin:
            flash("Anda tidak memiliki izin mengubah status laporan ini.", "danger")
            return redirect(url_for("main.item_detail", item_id=item_id))

        # Pembaruan info rak/pos oleh Admin/Pelapor
        if dropoff_point or locker_code:
            conn.execute(
                """
                UPDATE items
                SET handover_mode = 'dropoff',
                    dropoff_point = COALESCE(NULLIF(?, ''), dropoff_point),
                    locker_code = ?,
                    updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (dropoff_point, locker_code, item_id),
            )

        if new_status in ("open", "claimed", "returned", "archived"):
            old_status = row["status"]
            conn.execute(
                """
                UPDATE items
                SET status = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (new_status, item_id),
            )
            # Berikan +25 poin Pahlawan Kampus bila barang temuan resmi dikembalikan
            if new_status == "returned" and old_status != "returned" and row["report_type"] == "found":
                conn.execute(
                    "UPDATE users SET points = points + 25 WHERE id = ?",
                    (row["reporter_id"],),
                )
            flash(f"Status laporan diperbarui menjadi: {Config.STATUS_LABELS.get(new_status, new_status)}.", "success")
        else:
            flash("Informasi penyimpanan barang diperbarui.", "success")

        conn.commit()
    finally:
        conn.close()

    next_target = request.form.get("next")
    if next_target == "admin" and g.user.is_admin:
        return redirect(url_for("main.admin_panel"))
    return redirect(url_for("main.item_detail", item_id=item_id))


@bp.route("/barang/<int:item_id>/hapus", methods=["POST"])
@login_required
def delete_item(item_id: int):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            flash("Laporan tidak ditemukan.", "danger")
            return redirect(url_for("main.index"))

        if row["reporter_id"] != g.user.id and not g.user.is_admin:
            flash("Anda tidak berhak menghapus laporan ini.", "danger")
            return redirect(url_for("main.item_detail", item_id=item_id))

        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()
        flash("Laporan barang berhasil dihapus.", "info")
    finally:
        conn.close()

    if request.form.get("next") == "admin" and g.user.is_admin:
        return redirect(url_for("main.admin_panel"))
    return redirect(url_for("main.index"))


# ============================================================================
# 4. SISTEM KLAIM & PERTANYAAN VERIFIKASI
# ============================================================================

@bp.route("/barang/<int:item_id>/klaim", methods=["POST"])
@login_required
def submit_claim(item_id: int):
    secret_answer = request.form.get("secret_answer", "").strip()
    proof_note = request.form.get("proof_note", "").strip()

    if not secret_answer:
        flash("Jawaban verifikasi / detail bukti wajib diisi.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    conn = get_connection()
    try:
        item_row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if item_row is None:
            flash("Barang tidak ditemukan.", "danger")
            return redirect(url_for("main.index"))

        if item_row["reporter_id"] == g.user.id:
            flash("Anda tidak dapat mengajukan klaim pada laporan Anda sendiri.", "warning")
            return redirect(url_for("main.item_detail", item_id=item_id))

        if item_row["status"] in ("returned", "archived"):
            flash("Laporan ini sudah selesai dan tidak menerima klaim baru.", "warning")
            return redirect(url_for("main.item_detail", item_id=item_id))

        existing = conn.execute(
            "SELECT id FROM claims WHERE item_id = ? AND claimer_id = ? AND status = 'pending'",
            (item_id, g.user.id),
        ).fetchone()
        if existing:
            flash("Anda sudah memiliki pengajuan klaim yang sedang menunggu verifikasi.", "warning")
            return redirect(url_for("main.item_detail", item_id=item_id))

        conn.execute(
            """
            INSERT INTO claims (item_id, claimer_id, secret_answer, proof_note, status)
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (item_id, g.user.id, secret_answer, proof_note),
        )
        if item_row["status"] == "open":
            conn.execute(
                "UPDATE items SET status = 'claimed', updated_at = datetime('now', 'localtime') WHERE id = ?",
                (item_id,),
            )
        conn.commit()
        flash("Klaim berhasil dikirim! Tunggu verifikasi dari pelapor atau Petugas Pos Satpam.", "success")
    finally:
        conn.close()

    return redirect(url_for("main.item_detail", item_id=item_id))


@bp.route("/klaim/<int:claim_id>/aksi", methods=["POST"])
@login_required
def review_claim(claim_id: int):
    action = request.form.get("action", "").strip()
    admin_note = request.form.get("admin_note", "").strip()

    if action not in ("approve", "reject"):
        flash("Aksi tidak valid.", "danger")
        return redirect(url_for("main.index"))

    conn = get_connection()
    try:
        claim_row = conn.execute(
            """
            SELECT c.*, i.reporter_id, i.id AS item_id
            FROM claims c
            JOIN items i ON i.id = c.item_id
            WHERE c.id = ?
            """,
            (claim_id,),
        ).fetchone()

        if claim_row is None:
            flash("Data klaim tidak ditemukan.", "danger")
            return redirect(url_for("main.index"))

        if claim_row["reporter_id"] != g.user.id and not g.user.is_admin:
            flash("Anda tidak berhak memverifikasi klaim ini.", "danger")
            return redirect(url_for("main.item_detail", item_id=claim_row["item_id"]))

        new_claim_status = "approved" if action == "approve" else "rejected"
        conn.execute(
            """
            UPDATE claims
            SET status = ?, admin_note = ?, reviewed_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (new_claim_status, admin_note, claim_id),
        )

        if action == "approve":
            conn.execute(
                "UPDATE items SET status = 'claimed', updated_at = datetime('now', 'localtime') WHERE id = ?",
                (claim_row["item_id"],),
            )
            flash("Klaim disetujui! Kontak serah terima kini terbuka bagi pengklaim.", "success")
        else:
            # Jika tidak ada klaim aktif lain, kembalikan status barang ke 'open'
            remaining = conn.execute(
                "SELECT COUNT(*) FROM claims WHERE item_id = ? AND status IN ('pending', 'approved')",
                (claim_row["item_id"],),
            ).fetchone()[0]
            if remaining == 0:
                conn.execute(
                    "UPDATE items SET status = 'open', updated_at = datetime('now', 'localtime') WHERE id = ?",
                    (claim_row["item_id"],),
                )
            flash("Klaim ditolak.", "info")

        conn.commit()
        item_id = claim_row["item_id"]
    finally:
        conn.close()

    if request.form.get("next") == "admin" and g.user.is_admin:
        return redirect(url_for("main.admin_panel"))
    if request.form.get("next") == "activity":
        return redirect(url_for("main.my_activity"))
    return redirect(url_for("main.item_detail", item_id=item_id))


# ============================================================================
# 5. PUSAT STIKER QR PREVENTIF & SCAN TAG
# ============================================================================

@bp.route("/qr-stiker", methods=["GET", "POST"])
def qr_center():
    # Pencarian cepat kode QR oleh penemu barang
    lookup_code = request.args.get("lookup", "").strip().upper()
    if lookup_code:
        return redirect(url_for("main.tag_scan", code=lookup_code))

    if request.method == "POST":
        if g.user is None:
            flash("Silakan login untuk membuat Stiker QR barang Anda.", "warning")
            return redirect(url_for("main.login", next=url_for("main.qr_center")))

        item_name = request.form.get("item_name", "").strip()
        category = request.form.get("category", "").strip()
        notes = request.form.get("notes", "").strip()

        if not item_name or not category:
            flash("Nama barang dan kategori wajib diisi.", "danger")
            return redirect(url_for("main.qr_center"))

        code = QRService.generate_tag_code()
        scan_url = url_for("main.tag_scan", code=code, _external=True)
        qr_filename = f"qr_{code}.png"
        QRService.create_qr_image(scan_url, qr_filename)

        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO qr_tags (code, owner_id, item_name, category, notes, qr_filename, is_lost)
                VALUES (?, ?, ?, ?, ?, ?, 0)
                """,
                (code, g.user.id, item_name, category, notes, qr_filename),
            )
            conn.commit()
        finally:
            conn.close()

        flash(f"Stiker QR Preventif berhasil dibuat dengan kode {code}!", "success")
        return redirect(url_for("main.qr_center"))

    my_tags = []
    if g.user:
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM qr_tags WHERE owner_id = ? ORDER BY created_at DESC",
                (g.user.id,),
            ).fetchall()
            my_tags = [QRTag.from_row(r) for r in rows]
        finally:
            conn.close()

    return render_template("qr_center.html", my_tags=my_tags)


@bp.route("/qr-stiker/<int:tag_id>/toggle", methods=["POST"])
@login_required
def toggle_qr_lost(tag_id: int):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM qr_tags WHERE id = ?", (tag_id,)).fetchone()
        if row and (row["owner_id"] == g.user.id or g.user.is_admin):
            new_val = 0 if row["is_lost"] else 1
            conn.execute("UPDATE qr_tags SET is_lost = ? WHERE id = ?", (new_val, tag_id))
            conn.commit()
            flash("Status tanda kehilangan stiker QR diperbarui.", "success")
    finally:
        conn.close()
    return redirect(url_for("main.qr_center"))


@bp.route("/qr-stiker/<int:tag_id>/hapus", methods=["POST"])
@login_required
def delete_qr_tag(tag_id: int):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM qr_tags WHERE id = ?", (tag_id,)).fetchone()
        if row and (row["owner_id"] == g.user.id or g.user.is_admin):
            conn.execute("DELETE FROM qr_tags WHERE id = ?", (tag_id,))
            conn.commit()
            flash("Stiker QR dihapus.", "info")
    finally:
        conn.close()
    return redirect(url_for("main.qr_center"))


@bp.route("/tag/<code>")
def tag_scan(code: str):
    """Halaman publik saat penemu memindai atau memasukkan kode Stiker QR barang."""
    clean_code = code.strip().upper()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT t.*, u.name AS owner_name, u.nim AS owner_nim
            FROM qr_tags t
            JOIN users u ON u.id = t.owner_id
            WHERE UPPER(t.code) = ?
            """,
            (clean_code,),
        ).fetchone()
    finally:
        conn.close()

    tag = QRTag.from_row(row)
    return render_template("tag_scan.html", tag=tag, searched_code=clean_code)


# ============================================================================
# 6. DASHBOARD STATISTIK & PAHLAWAN KAMPUS
# ============================================================================

@bp.route("/statistik")
def stats():
    conn = get_connection()
    try:
        data = AnalyticsService.get_dashboard_stats(conn)
    finally:
        conn.close()
    return render_template("stats.html", stats=data)


# ============================================================================
# 7. AKTIVITAS SAYA & PANEL ADMIN / POS SATPAM
# ============================================================================

@bp.route("/aktivitas")
@login_required
def my_activity():
    conn = get_connection()
    try:
        my_item_rows = conn.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            WHERE i.reporter_id = ?
            ORDER BY i.created_at DESC
            """,
            (g.user.id,),
        ).fetchall()
        my_items = [ItemReport.from_row(r) for r in my_item_rows]

        # Klaim masuk ke barang yang saya laporkan
        incoming_rows = conn.execute(
            """
            SELECT c.*, u.name AS claimer_name, u.nim AS claimer_nim, u.phone AS claimer_phone,
                   i.title AS item_title, i.report_type AS item_type
            FROM claims c
            JOIN items i ON i.id = c.item_id
            JOIN users u ON u.id = c.claimer_id
            WHERE i.reporter_id = ?
            ORDER BY CASE WHEN c.status = 'pending' THEN 0 ELSE 1 END, c.created_at DESC
            """,
            (g.user.id,),
        ).fetchall()
        incoming_claims = [ClaimRequest.from_row(r) for r in incoming_rows]

        # Klaim yang saya ajukan ke barang orang lain
        outgoing_rows = conn.execute(
            """
            SELECT c.*, u.name AS claimer_name, u.nim AS claimer_nim, u.phone AS claimer_phone,
                   i.title AS item_title, i.report_type AS item_type
            FROM claims c
            JOIN items i ON i.id = c.item_id
            JOIN users u ON u.id = c.claimer_id
            WHERE c.claimer_id = ?
            ORDER BY c.created_at DESC
            """,
            (g.user.id,),
        ).fetchall()
        outgoing_claims = [ClaimRequest.from_row(r) for r in outgoing_rows]

        tag_rows = conn.execute(
            "SELECT * FROM qr_tags WHERE owner_id = ? ORDER BY created_at DESC",
            (g.user.id,),
        ).fetchall()
        my_tags = [QRTag.from_row(r) for r in tag_rows]
    finally:
        conn.close()

    return render_template(
        "my_activity.html",
        my_items=my_items,
        incoming_claims=incoming_claims,
        outgoing_claims=outgoing_claims,
        my_tags=my_tags,
    )


@bp.route("/admin")
@admin_required
def admin_panel():
    conn = get_connection()
    try:
        stats = AnalyticsService.get_dashboard_stats(conn)

        all_item_rows = conn.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.nim AS reporter_nim, u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.reporter_id
            ORDER BY i.created_at DESC
            """
        ).fetchall()
        all_items = [ItemReport.from_row(r) for r in all_item_rows]

        # Khusus barang titipan di Pos Satpam / Layanan Kampus yang masih aktif
        dropoff_items = [
            it for it in all_items if it.is_found and it.is_dropoff and it.status in ("open", "claimed")
        ]
        overdue_count = sum(1 for it in dropoff_items if it.is_storage_overdue)

        pending_rows = conn.execute(
            """
            SELECT c.*, u.name AS claimer_name, u.nim AS claimer_nim, u.phone AS claimer_phone,
                   i.title AS item_title, i.report_type AS item_type
            FROM claims c
            JOIN items i ON i.id = c.item_id
            JOIN users u ON u.id = c.claimer_id
            WHERE c.status = 'pending'
            ORDER BY c.created_at ASC
            """
        ).fetchall()
        pending_claims = [ClaimRequest.from_row(r) for r in pending_rows]
    finally:
        conn.close()

    return render_template(
        "admin.html",
        stats=stats,
        all_items=all_items,
        dropoff_items=dropoff_items,
        overdue_count=overdue_count,
        pending_claims=pending_claims,
    )


@bp.route("/admin/export-csv")
@admin_required
def export_csv():
    conn = get_connection()
    try:
        csv_content = ExportService.export_items_csv(conn)
    finally:
        conn.close()

    filename = f"rekap_campusfind_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return Response(
        csv_content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
