"""
Entry Point Utama Aplikasi CampusFind (Lost & Found 1 Kampus).

Cara menjalankan:
    python main.py

Server berjalan di 0.0.0.0:5000 sehingga otomatis bisa dibuka:
1. Dari laptop sendiri : http://127.0.0.1:5000
2. Dari HP di Wi-Fi/Hotspot yang sama : http://<IP-LAPTOP>:5000
"""

import socket

from app import create_app


def get_local_ip() -> str:
    """Mendeteksi alamat IP lokal laptop agar mudah dibuka dari browser HP."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


app = create_app()


if __name__ == "__main__":
    host = "0.0.0.0"
    port = 5000
    local_ip = get_local_ip()

    print("=" * 62)
    print("  CampusFind - Aplikasi Lost & Found 1 Kampus (Tema Merah-Biru)")
    print("=" * 62)
    print(f"  Buka di Laptop : http://127.0.0.1:{port}")
    print(f"  Buka di HP     : http://{local_ip}:{port}  (1 Wi-Fi / Hotspot)")
    print("-" * 62)
    print("  Akun Demo Admin/Satpam : admin@kampus.ac.id / admin123")
    print("  Akun Demo Mahasiswa    : rina@kampus.ac.id  / mahasiswa123")
    print("  Tekan Ctrl + C untuk menghentikan server.")
    print("=" * 62)

    app.run(host=host, port=port, debug=True)
