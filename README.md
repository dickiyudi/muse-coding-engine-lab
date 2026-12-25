# Lab Task Board

Aplikasi pengujian Muse Coding Engine: frontend sederhana, backend API CRUD,
database SQLite, automated tests, CI. Standard library Python saja untuk aplikasi;
ruff/bandit hanya alat tes di CI.

## Menjalankan
```bash
python3 app.py            # http://127.0.0.1:8000
PORT=9000 TASK_DB=/tmp/tasks.db python3 app.py
```

## Endpoint
- `GET /health` — status aplikasi dan database
- `GET /api/tasks` — daftar task
- `POST /api/tasks` — buat task `{title, description?, status?}`
- `GET /api/tasks/{id}` — detail
- `PATCH /api/tasks/{id}` — ubah title/description/status
- `DELETE /api/tasks/{id}` — hapus

Status valid: `pending`, `in_progress`, `done`. Judul kosong, status tidak valid,
field tak dikenal, tipe salah, dan JSON rusak ditolak `400`; ID tidak ada `404`.

## Tes
```bash
python3 -m unittest discover -s tests -v
```

## Batasan lab
Tanpa autentikasi, hanya bind 127.0.0.1, database runtime `tasks.db` tidak di-commit.
Bukan untuk produksi. Merge ke main menunggu persetujuan mas isa.
