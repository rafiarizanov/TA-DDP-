"""
Inisialisasi Aplikasi Flask CampusFind.
"""

from flask import Flask, g, session

from app.config import Config
from app.database import get_connection, init_db
from app.models import User


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # Pastikan database & tabel sudah siap saat aplikasi dijalankan
    init_db()

    @app.before_request
    def load_current_user():
        """Memuat data pengguna yang sedang login ke variabel global `g.user`."""
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
            return

        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            g.user = User.from_row(row)
        finally:
            conn.close()

    @app.context_processor
    def inject_globals():
        """Menyediakan variabel umum ke semua template HTML secara otomatis."""
        return {
            "app_name": Config.APP_NAME,
            "campus_name": Config.CAMPUS_NAME,
            "campus_tagline": Config.CAMPUS_TAGLINE,
            "current_user": getattr(g, "user", None),
            "categories": Config.CATEGORIES,
            "buildings": Config.BUILDINGS,
            "dropoff_points": Config.DROPOFF_POINTS,
            "storage_max_days": Config.STORAGE_MAX_DAYS,
        }

    # Daftarkan semua rute halaman
    from app.routes import bp

    app.register_blueprint(bp)
    return app
