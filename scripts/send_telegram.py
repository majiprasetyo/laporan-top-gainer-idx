#!/usr/bin/env python3
"""Kirim teks ke Telegram lewat Bot API, dipecah per 4000 karakter.

Pemakaian:
  python scripts/send_telegram.py --file laporan.md
  python scripts/send_telegram.py --text "Laporan top gainer gagal: ..."

Butuh env TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID (dari GitHub Secrets).
Dicoba dulu dengan parse_mode Markdown; kalau Telegram menolak format, dikirim ulang polos.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

LIMIT = 4000


def chunks(text: str, limit: int = LIMIT) -> list[str]:
    out, buf = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:  # baris super panjang: potong paksa
            if buf:
                out.append(buf)
                buf = ""
            out.append(line[:limit])
            line = line[limit:]
        if len(buf) + len(line) > limit:
            out.append(buf)
            buf = ""
        buf += line
    if buf.strip():
        out.append(buf)
    return out


def send(token: str, chat_id: str, text: str, markdown: bool) -> tuple[bool, str]:
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"}
    if markdown:
        payload["parse_mode"] = "Markdown"
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=urllib.parse.urlencode(payload).encode(),
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return True, resp.read().decode()[:200]
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}: {exc.read().decode()[:300]}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--text")
    args = ap.parse_args()

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diisi di Secrets", file=sys.stderr)
        return 1

    text = open(args.file, encoding="utf-8").read() if args.file else args.text
    parts = chunks(text)
    failed = 0
    for i, part in enumerate(parts, 1):
        ok, info = send(token, chat_id, part, markdown=True)
        if not ok and "400" in info:  # format Markdown ditolak -> kirim polos
            ok, info = send(token, chat_id, part, markdown=False)
        print(f"bagian {i}/{len(parts)}: {'ok' if ok else 'GAGAL ' + info}")
        failed += 0 if ok else 1
        time.sleep(1.1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
