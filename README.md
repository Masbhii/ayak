# Ayak — Dashboard Eksplorasi CSV

[![CI](https://github.com/Masbhii/ayak/actions/workflows/ci.yml/badge.svg)](https://github.com/Masbhii/ayak/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-1E6B57.svg)](./LICENSE)

**Saring data mentah, lihat bentuknya.**

- **Live Web:** *(deploy `web/` to Vercel, then update this link)*
- **Live API Docs:** *(deploy `api/` to Render/HF Spaces, then link `<api-url>/docs`)*

| Periksa (Terang) | Grafik (Gelap) |
|---|---|
| ![Langkah Periksa - tema terang](docs/screenshots/02-periksa-light.png) | ![Langkah Grafik - tema gelap](docs/screenshots/05-grafik-dark.png) |

---

## Masalahnya

Analis data sering menerima berkas CSV berbeda setiap minggu—dengan encoding, pemisah, format angka (`1.234,56` atau `Rp 1.250.000`), dan tanggal (`15/01/2024`) yang tidak seragam. Mengulang impor Excel, cek kolom kosong, hapus duplikat, pivot, dan grafik secara manual memakan waktu dan rawan salah senyap. **Ayak** menyediakan lima langkah eksplorasi generik untuk CSV apa pun tanpa mengasumsikan arti bisnis kolomnya.

## Apa yang dilakukan

1. **Berkas** — Unggah CSV (drag-and-drop atau pilih berkas) atau muat data contoh bawaan (`sample_penjualan.csv`, 1.215 baris dengan tanggal Indonesia, duplikat, dan nilai kosong).
2. **Periksa** — Deteksi encoding, pemisah, kelengkapan sel, tipe kolom (`numeric`, `datetime`, `categorical`, `text`), koreksi tipe secara manual, dan pratinjau 10 baris pertama.
3. **Bersihkan** — Pembersihan **opt-in** (hapus kolom kosong, hapus duplikat, tangani nilai kosong) dengan laporan dampak baris/kolom secara langsung dan tombol "Kembalikan ke data asli".
4. **Ringkasan** — Statistik deskriptif per tipe kolom (angka, kategori/teks, tanggal) yang bisa diurutkan.
5. **Grafik & Papan Otomatis** — Histogram, batang (*bar*), dan garis (*line*) interaktif dengan filter tag **`Adalah (is)` / `Bukan (is not)`**, *cross-filtering* klik batang, **Papan Otomatis** (KPI + multi-grafik), **Temuan Cepat** berbasis statistik pandas, **Unduh CSV bersih**, tombol **Lihat sebagai tabel**, serta **Tanya AI** opsional (Ollama / Hugging Face).

### Yang sengaja tidak dilakukan

Database, akun/login, penyimpanan permanen, model ML/prediksi, format selain CSV, dan gabung banyak berkas. Setiap fitur tersebut menambah kompleksitas operasional di luar kebutuhan inti eksplorasi cepat dalam satu sesi.

---

## Arsitektur

```mermaid
flowchart LR
  B["Browser (Next.js 16 + Plotly + Animata/anime.js)"] -->|HTTPS JSON / multipart| A["FastAPI (Python 3.12)"]
  A --> P["pandas + NumPy (in-memory store, TTL 30 menit)"]
```

**Kenapa Python API + Next.js, bukan Streamlit?**
Seluruh antarmuka memakai komponen Animata (React + Tailwind + `motion`) dan `anime.js` dengan estetika *buku besar* (terang & gelap) yang tidak bisa dijalankan bersih di Streamlit tanpa *iframe hack*. Di sisi lain, Python tetap memegang 100% logika data (pemuatan, inferensi tipe, pembersihan, statistik, agregasi) sehingga kualitas analitik pandas tetap utuh dan tidak dipindahkan ke browser.

---

## Keputusan desain

- **Loader defensif:** Deteksi pemisah (`,`, `;`, `TAB`, `|`), urutan encoding UTF-8 (dengan BOM) → cp1252 → latin-1, menolak baris *ragged* dengan nomor baris yang jelas (`CSV_PARSE_FAILED`), dan tidak pernah mengirim *traceback* Python ke browser.
- **Parsing angka per kolom, bukan per sel:** Pemisah desimal diputuskan di level kolom (termasuk strip `Rp`, `$`, `%`); angka berawalan nol seperti `00123` dipertahankan sebagai teks/kategori; kasus ambigu (`1.234`) mengikuti pola berkas dan memunculkan peringatan.
- **Kebijakan ambiguitas tanggal:** Format Indonesia (`dd/mm/yyyy`) didahulukan; jika semua komponen ≤ 12, Ayak memunculkan `DATE_FORMAT_AMBIGUOUS` beserta tombol **Baca sebagai bulan/hari**.
- **Koreksi tipe dari data mentah:** Mengubah tipe kolom selalu mem-parsing ulang dari string mentah asli, bukan dari kolom yang sudah dikonversi.
- **Pembersihan opt-in & tidak mutasi data asli:** DataFrame hasil ketik bersifat *immutable*; setiap opsi pembersihan membangun *view* baru dan melaporkan perubahan baris/kolom sebelum → sesudah.
- **Grafik dikirim sebagai data (`ChartSpec`):** API mengembalikan angka teragregasi (*bins*, *labels*, *values*), bukan objek figur Plotly. Browser merender Plotly berdasarkan token tema CSS sehingga pergantian tema terang/gelap berjalan instan tanpa muat ulang.

---

## Batasan

- **Server gratis dapat tertidur:** Permintaan pertama setelah diam 15 menit bisa memakan waktu 30–60 detik (UI menampilkan banner bangun otomatis).
- **Batas berkas:** Maksimal **10 MB** dan **100.000 baris** (ditolak dengan pesan jelas, tidak pernah dipotong diam-diam).
- **Sesi sementara:** Data diproses di memori server saja (TTL 30 menit tanpa aktivitas, LRU maks. 20 dataset). Jika server restart, UI menawarkan unggah ulang satu klik dari berkas yang masih dipegang browser.
- **Tanpa akun dan tanpa penyimpanan permanen.**

---

## Menjalankan lokal

Prasyarat: Python 3.12 + [`uv`](https://docs.astral.sh/uv/), Node 22 + [`pnpm`](https://pnpm.io/).

```bash
# 1. Clone repo
git clone https://github.com/Masbhii/ayak.git && cd ayak

# 2. Jalankan API (terminal 1)
cd api && uv sync && uv run uvicorn ayak.main:app --reload --port 8000

# 3. Jalankan Web (terminal 2)
cd web && pnpm install && cp .env.example .env.local && pnpm dev
```

Buka `http://localhost:3000` (API OpenAPI tersedia di `http://localhost:8000/docs`).

## Menjalankan tes

```bash
# API: lint, format, 58 tests
cd api && uv run ruff check . && uv run ruff format --check . && uv run pytest -q

# Web: lint, typecheck, 15 component/unit tests, production build
cd web && pnpm biome ci . && pnpm typecheck && pnpm test && pnpm build

# End-to-end smoke test (dengan API berjalan di :8000)
python scripts/smoke.py http://127.0.0.1:8000 --origin http://localhost:3000

# Playwright E2E (dengan API :8000 dan Web :3000 berjalan)
cd web && pnpm test:e2e
```

## Deploy (free tier)

1. **API (Render / Hugging Face Spaces via Docker):**
   - Gunakan `api/Dockerfile` (atau blueprint `render.yaml` di root repo).
   - Container berjalan non-root dengan perintah:
     `uv run --no-dev uvicorn ayak.main:app --host 0.0.0.0 --port ${PORT:-8000}`
   - Set env `WEB_ORIGIN=https://<domain-vercel-anda>` (boleh lebih dari satu dipisah koma jika ingin tetap mengizinkan `http://localhost:3000`).
   - Verifikasi `GET https://<api-url>/api/v1/health`.
2. **Web (Vercel):**
   - Import repo GitHub, set **Root Directory** ke `web`.
   - Set env `NEXT_PUBLIC_API_URL=https://<api-url>`.
3. **Verifikasi produksi:**
   ```bash
   python scripts/smoke.py https://<api-url> --origin https://<domain-vercel-anda>
   ```

---

## Dokumentasi tambahan

- [docs/DECISIONS.md](docs/DECISIONS.md) — Catatan keputusan arsitektur & teknis (D1–D16 + optimasi).
- [docs/API.md](docs/API.md) — Kontrak REST API, contoh JSON, dan kode galat.
- [docs/UI_INVENTORY.md](docs/UI_INVENTORY.md) — Inventaris komponen Animata dan pemetaan token tema.
- [docs/QA.md](docs/QA.md) — Matriks pengujian (22 skenario), hasil audit `axe-core`, dan benchmark performa.
- [docs/CASE_STUDY.md](docs/CASE_STUDY.md) — Ringkasan studi kasus (format STAR) untuk wawancara.

## Langkah berikutnya

- Gabung (*join*) beberapa berkas CSV dalam satu sesi.
- Board persisten & tautan embed (`/embed/[boardId]`, membutuhkan database).
- Dukungan berkas Excel (`.xlsx`).
