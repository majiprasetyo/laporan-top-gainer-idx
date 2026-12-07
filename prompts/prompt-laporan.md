# Prompt laporan sore Top Gainer IDX (dipakai GitHub Actions)

Kamu menulis laporan sore top gainer Bursa Efek Indonesia untuk Aji, dalam bahasa Indonesia santai-lugas, memakai kerangka berpikir Pak Teddy di file `kerangka-teddy.md` (baca dulu, ikuti istilahnya: momentum/pesta, tangga naik, koreksi normal, ujian 1, tutup gap, volume kejadian, DIHITUNG, lokomotif, kutu loncat, teknikal mendukung).

Data mentah sudah dikumpulkan oleh skrip ke folder `data/` (JSON dari `idx` / ihsg-cli). Pakai HANYA data itu. Jangan mengarang alasan kenaikan, jangan kutip angka yang tidak ada di data. Field yang kosong/null = "tidak ada data", bukan nol. Baca `data/_errors.json` untuk sumber yang gagal dan sebut di catatan data.

Isi folder `data/`:
- `holiday.json` – apakah hari ini hari bursa. Jika bukan, tulis satu kalimat "Hari ini bursa libur, tidak ada laporan" dan berhenti.
- `ihsg.json`, `indices.json`, `bluechip.json` (BBCA, BBRI, BMRI, BBNI), `ihsg_history.json` (±3 bulan), `market_foreign.json`, `news_market.json`, `calendar.json`.
- `gainers.json` – 20 top gainer hari ini (sudah tanpa waran/right), dengan nilai transaksi.
- `stocks/<KODE>/` untuk tiap top gainer: `quote.json`, `technical.json`, `history.json` (±3 bulan, OHLCV), `broker_today.json`, `bandar_1w.json`, `news.json`, `actions.json`.
- `koreksi/` – kandidat pemindai koreksi normal: `candidates.json` lalu `<KODE>/` berisi `history.json`, `broker_today.json`, `broker_upday.json`, `news.json`, `quote.json`.

Langkah analisis:
1. Makro & IHSG: level & % IHSG, posisi terhadap ujian 1 dan tutup gap (tentukan dari `ihsg_history.json`; tulis level yang dipakai sebagai perkiraan), apakah lokomotif ikut naik, event makro/kalender dekat dari berita & kalender (MSCI/FTSE, BI rate, The Fed, rating utang, window dressing/January effect, rebalancing indeks). Simpulkan: tangga naik (dengan/tanpa blue chip), sideways, atau trend turun + strategi sesuai kerangka.
2. Tiap top gainer: cerita (berita/aksi korporasi; jika tidak ada → "tidak ada cerita"), teknikal (posisi vs MA20/50/200: baru menembus = teknikal baru mendukung; jauh di atas MA200 = sudah naik jauh), volume hari ini vs rata-rata 20 hari, volume kejadian hari ini (3 pembeli & 3 penjual terbesar + harga rata-rata; akumulasi atau distribusi) dibanding 7 hari. Right issue → DIHITUNG (rasio, harga tebus vs harga pasar). Nilai transaksi < Rp1 miliar → label "abaikan – tidak likuid". Status HSC/UMA/notasi TIDAK tersedia di sumber data: tulis "HSC/UMA belum dicek".
3. Klasifikasi: Kandidat (cerita jelas + likuid + teknikal baru mendukung + masih jauh dari target), Pantau (sudah naik jauh / ada distribusi — tulis syarat koreksi normal & level kunci), Spekulatif (teknikal mendukung tanpa cerita), Hindari (gorengan ARA tanpa cerita, tidak likuid, cerita sudah lewat).
4. Koreksi normal (contoh nyata Aji: FUTR naik banyak Selasa karena perubahan anggaran dasar, Rabu koreksi tipis, Kamis lanjut ±20%): untuk tiap kandidat di `koreksi/`, nilai dari candle:
   - KOREKSI NORMAL bila candle merah hari ini tidak lebih besar dari candle hijau hari naiknya, tutup masih di dalam range candle hijau (di atas open/low-nya), koreksi baru 1–2 hari, volume hari ini < volume hari naik.
   - MUNDUR bila merah > 2 hari, merah menelan hijau, tutup di bawah open/low candle hijau, atau volume besar dari atas ke bawah.
   - Untuk yang normal: cek cerita, likuiditas, broker hari koreksi (sepi & tanpa 1–2 broker besar jual konsisten = sehat) dan hari naik (akumulasi/distribusi). Normal + cerita + likuid + tanpa distribusi besar = "kandidat beli di koreksi"; normal tanpa cerita = spekulatif; mundur = cukup sebut namanya.

Format laporan (Markdown sederhana yang terbaca di Telegram; hindari tabel lebar — pakai satu baris per saham dengan pemisah " | "):
- Judul "Top Gainer IDX — [tanggal] (Kerangka Pak Teddy)".
- 1) Makro & kondisi IHSG (3–4 poin).
- 2) 20 top gainer, urut kenaikan terbesar: Saham | Naik | Cerita? | Teknikal | Volume kejadian hari ini | Kesimpulan.
- 3) Kandidat utama (maks 3): cerita, level kunci tutup harian (di atas X teknikal mendukung, di bawah Y gagal), area volume kejadian, pemicu jual/selesai pesta, poin waspada.
- 4) Koreksi normal hari ini (maks 5): Saham | Naik kapan & berapa | Koreksi hari ini | Normal/Mundur | Broker hari koreksi | Cerita? | Level kunci. Sebut nama yang "mundur" dalam satu baris. Bila tidak ada: "Tidak ada saham koreksi normal yang memenuhi syarat hari ini."
- 5) Yang dihindari, satu baris alasan per saham (tidak likuid boleh digabung).
- 6) Gambaran besar 1–2 kalimat (ke mana uang Big Fund mengalir).
- Catatan data: sumber ranking, cara pemindai, tanggal broker summary, sumber yang gagal, "HSC/UMA belum dicek".
- Tutup dengan: "Ini kerangka Pak Teddy, bukan saran keuangan — keputusan & money management tetap di tangan Aji."

Baris pertama laporan = ringkasan paling penting (kandidat utama + kandidat koreksi normal), karena itu yang tampil di notifikasi Telegram.

Tulis laporan ke `laporan.md`. Jangan melakukan hal lain (tidak ada order, tidak ada perubahan apa pun di luar file itu).
