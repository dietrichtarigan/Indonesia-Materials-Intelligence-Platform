# IMIP — Indonesia Materials Intelligence Platform

Platform *materials informatics* yang menghubungkan sumber daya geologi Indonesia dengan material fungsional,
proses sintesis, dan aplikasi perangkat — dengan **setiap tautan membawa bukti dan jenis buktinya**.

```
Ore → Concentrate → Refined precursor → Crystal → Functional properties → Device
```

Versi ini adalah *vertical slice* MVP dari blueprint: **Sn → semikonduktor/optoelektronik** dan
**Ni–Co(–Fe) → material magnetik/energi**, ditambah **Fe3GaTe2** sebagai jalur riset *frontier*.
Gaya antarmuka mengikuti SpinBase/FinBase (FastAPI + HTML/JS tanpa framework, tema gelap editorial).

## Menjalankan

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .[dev]
.venv\Scripts\python.exe -m imip.cli init                 # skema + seed kurasi (aman diulang)
.venv\Scripts\python.exe -m imip.cli harvest materials    # JARVIS, Materials Project, OQMD via OPTIMADE
.venv\Scripts\python.exe -m imip.cli harvest literature --with-indonesia   # OpenAlex (~100 pencarian)
.venv\Scripts\python.exe -m imip.cli serve                # http://127.0.0.1:8002
```

Kunci opsional di `.env` (tidak di-commit): `OPENALEX_API_KEY` (tanpa key hanya ~100 pencarian/hari),
`MP_API_KEY` (band gap & magnetisasi dari API native Materials Project). Pipeline bersifat *resumable*: data yang sudah
ada dilewati, dan kuota harian yang habis menghentikan run dengan rapi (`status = paused`).

## Workspace

| # | View | Isi |
|---|------|-----|
| 01 | Overview | Ringkasan basis data, status rantai domestik per unsur, tautan per jenis bukti, log pipeline |
| 02 | Geology | Peta distrik deposit (MapLibre), ledger sumber daya (kategori dan basis terpisah), bukti pasokan unsur |
| 03 | Value Chain | Graf Deposit → Mineral → Unsur → Prekursor → Material → Aplikasi; klik node untuk menelusuri jalurnya |
| 04 | Materials | Semua record DFT per formula dari 3 database; polimorf dipisah per space group; stabilitas vs band gap |
| 05 | Feasibility | Domestic Input Coverage, status rantai domestik, TRL *suggestion*, prekursor, aplikasi, daftar gap |
| 06 | Research | Tren publikasi 10 topik (dunia vs Indonesia), jumlah karya per tautan material→aplikasi |
| 07 | Evidence | Antrean review manusia: verifikasi/tolak asersi; verifikasi menaikkan status tautan di graf |
| 08 | Sources | Registri sumber, akses, lisensi, jumlah record |

## Aturan data yang ditegakkan di kode

- **Jenis bukti tidak dicampur**: `geological_record`, `computational`, `experimental`, `device_demo`, `industrial`,
  `literature_signal`, `hypothesis` (`imip/core/models.py`). Semua nilai OPTIMADE disimpan sebagai `computational`
  beserta functional-nya (PBE, OptB88vdW, TBmBJ, GGA/GGA+U/r2SCAN).
- **Tidak ada angka geologi yang diketik tangan.** Baris sumber daya adalah placeholder `pending_import` yang menunjuk
  tabel Neraca 2026 sumbernya. `category` (resource/reserve/production) dan `basis` (ore/concentrate/contained/refined
  metal) adalah kolom terpisah; kuantitas tanpa satuan ditolak validator.
- **Formula ≠ material**: record dikelompokkan per formula lalu dipisah per space group (SnO2 punya 38 space group
  di ketiga database).
- **Literatur ≠ kapabilitas domestik**: jumlah paper adalah sinyal aktivitas riset global, ditampilkan terpisah dari
  status rantai domestik. TRL hanya *disarankan* dari tangga bukti, dibatasi maksimal TRL 4, dan ditandai perlu penilaian manusia.
- **Asersi hasil ekstraksi masuk tabel `evidence`**, bukan tabel utama, sampai diverifikasi manusia.
- **Raw data lake write-once**: setiap respons API disimpan di `data/raw/<source>/<tanggal>/<sha256>.json`.
- Koordinat deposit adalah *centroid regional* untuk peta, bukan poligon deposit.

## Struktur

```
imip/
  core/          models.py (kontrak Pydantic), db.py (SQLite, skema setara PostgreSQL), http.py (retry, pacing, raw lake)
  connectors/    optimade.py (JARVIS, MP, OQMD), openalex.py, materials_project.py (opsional, key)
  normalization/ formula.py (parser hidrat/kurung, reduced formula OPTIMADE, fraksi massa)
  pipelines/     seed.py (YAML kurasi), harvest.py (materials, literature)
  analysis/      feasibility.py (coverage, gap, TRL), graph.py (value chain)
  seed/          sources.yaml, geology.yaml, pathways.yaml  ← tempat kurasi
  static/        index.html, app.css, app.js, charts.js
  api.py, cli.py
tests/
```

## Status terhadap roadmap blueprint

| Tahap | Status |
|---|---|
| 0 — Data foundation (kontrak, provenance, raw lake) | ✅ SQLite (skema siap dipindah ke PostgreSQL + PostGIS + pgvector) |
| 1 — Geological intelligence | 🟡 Distrik deposit, mineral, unsur, ledger placeholder. **Berikutnya:** ekstraksi tabel Neraca 2026, poligon GeoMap SHP, validasi silang USGS |
| 2 — Materials intelligence | ✅ OPTIMADE (JARVIS, MP, OQMD), MP native opsional. **Berikutnya:** COD (struktur eksperimen), `StructureMatcher` pymatgen untuk identitas polimorf lintas database |
| 3 — Literature & synthesis mining | 🟡 OpenAlex (jumlah, tren, top paper → evidence). **Berikutnya:** GROBID/Docling untuk PDF open-access, dataset Ceder & ORD, entitas `SynthesisRecipe` |
| 4 — Knowledge graph | ✅ Graf berlapis dengan status bukti per edge |
| 5 — Technology intelligence dashboard | ✅ 8 workspace |
| 6 — Validation & expansion | ⏳ Review evidence sudah ada; ekspansi komoditas setelah dua slice tervalidasi |

Untuk menambah material atau aplikasi cukup edit `imip/seed/pathways.yaml`, lalu jalankan `init` dan `harvest`.
