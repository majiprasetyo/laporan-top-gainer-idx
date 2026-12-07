# Laporan sore Top Gainer IDX (kerangka Pak Teddy)

Setiap Senin–Jumat pukul 17:20 WIB, GitHub Actions:

1. `scripts/collect.py` mengumpulkan data pasar ke `data/` memakai [ihsg-cli](https://github.com/fzn0x/idx) (`npx -y ihsg-cli -o json ...`): IHSG, indeks, blue chip, net asing, berita, kalender, 20 top gainer (tanpa waran/right) beserta quote, teknikal, histori 3 bulan, broker summary IPOT hari ini (board regular), bandar 1 minggu, berita, aksi korporasi, dan pemindai koreksi normal (`data/koreksi/`). Hari libur bursa → berhenti tanpa mengirim apa pun.
2. Claude (`anthropics/claude-code-action`) membaca `prompts/prompt-laporan.md` + `prompts/kerangka-teddy.md` dan menulis `laporan.md` hanya dari data itu (tanpa Bash/web).
3. `laporan.md` dikirim ke Telegram (dipecah per 4000 karakter). Kalau pengumpulan data atau Claude gagal total, yang dikirim: `Laporan top gainer gagal: [alasan]`.
4. Folder `data/` dan `laporan.md` disimpan sebagai artifact run (30 hari).

Hanya membaca data pasar publik (Yahoo/MSN, idx.co.id, IPOT, Kontan/CNBC). Tidak ada login Stockbit, tidak ada order, tidak ada password/token di repo.

## Isi 3 secrets

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Nama | Isi |
|---|---|
| `ANTHROPIC_API_KEY` | API key dari https://console.anthropic.com (Settings → API Keys) |
| `TELEGRAM_BOT_TOKEN` | Token bot dari @BotFather (`/newbot`) |
| `TELEGRAM_CHAT_ID` | ID chat tujuan. Kirim pesan apa saja ke bot, lalu buka `https://api.telegram.org/bot<TOKEN>/getUpdates` dan ambil `message.chat.id` (untuk grup biasanya diawali `-100`) |

## Tes manual

Repo → **Actions → "Laporan sore top gainer IDX" → Run workflow** (pilih apakah hasil dikirim ke Telegram). Setelah selesai, buka run tersebut:

- Log langkah **Kumpulkan data pasar** menampilkan setiap perintah `ok`/`GAGAL` dan ringkasan per sumber.
- Artifact `laporan-<run_id>` berisi `data/` dan `laporan.md`. Cek `data/_sources.json` (sumber yang berhasil/gagal), `data/_errors.json` (detail error, mis. Cloudflare/blocked), dan `data/_broker_check.json` (apakah broker summary IPOT sudah memuat sesi hari ini).

Lewat CLI: `gh workflow run laporan.yml -f send_telegram=false` lalu `gh run watch`.

## Menjalankan lokal

```sh
npm i -g ihsg-cli
python scripts/collect.py            # isi data/
REPORT_DATE=2026-12-07 python scripts/collect.py   # tanggal lain (untuk broker --date)
```

Pengaturan lewat env: `IDX_CMD` (default `npx -y ihsg-cli`), `IDX_DELAY` (jeda antar request, default 1 detik), `IDX_TIMEOUT`.

## Mengubah jam

Edit `cron` di `.github/workflows/laporan.yml` (dalam UTC; WIB = UTC+7). Jadwal GitHub Actions bisa terlambat 5–30 menit di jam sibuk.
