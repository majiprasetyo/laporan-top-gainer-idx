#!/usr/bin/env python3
"""Kumpulkan data pasar IDX ke folder data/ untuk laporan sore top gainer.

Hanya MEMBACA data pasar publik lewat ihsg-cli (`idx`): Yahoo/MSN, idx.co.id,
IPOT (Indo Premier), Kontan/CNBC. Tidak login Stockbit, tidak menyimpan rahasia.

Setiap perintah yang gagal dicatat di data/_errors.json dan TIDAK membuat skrip gagal.
Skrip hanya keluar dengan kode != 0 bila data inti (daftar top gainer) tidak bisa
didapat sama sekali, supaya workflow bisa mengirim pesan "Laporan top gainer gagal".

Output untuk GitHub Actions (GITHUB_OUTPUT):
  trading=true|false   apakah hari ini hari bursa
  fatal=<alasan>       diisi bila pengumpulan gagal total
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

WIB = timezone(timedelta(hours=7))
DATA = Path(os.environ.get("DATA_DIR", "data"))
IDX_CMD = shlex.split(os.environ.get("IDX_CMD", "npx -y ihsg-cli"))
if IDX_CMD and shutil.which(IDX_CMD[0]):  # Windows: npx -> npx.cmd
    IDX_CMD[0] = shutil.which(IDX_CMD[0])
# Setelah N kegagalan beruntun dari satu sumber (mis. IPOT diblokir), sisa panggilan ke sumber itu dilewati.
SKIP_AFTER = int(os.environ.get("IDX_SKIP_AFTER", "6"))
DELAY = float(os.environ.get("IDX_DELAY", "1.0"))  # jeda antar request (detik)
TIMEOUT = int(os.environ.get("IDX_TIMEOUT", "150"))
TODAY = os.environ.get("REPORT_DATE") or datetime.now(WIB).strftime("%Y-%m-%d")

BLUECHIP = ["BBCA", "BBRI", "BMRI", "BBNI"]
N_GAINERS = 20
KOREKSI_MAX = 8
MIN_VALUE = 1_000_000_000  # Rp1 miliar

ERRORS: list[dict] = []
SOURCES: dict[str, list[bool]] = {}  # sumber -> daftar sukses/gagal per panggilan


def source_down(source: str) -> bool:
    hist = SOURCES.get(source, [])
    return SKIP_AFTER > 0 and len(hist) >= SKIP_AFTER and not any(hist[-SKIP_AFTER:])


def log(msg: str) -> None:
    print(f"[collect {datetime.now(WIB):%H:%M:%S}] {msg}", flush=True)


def set_output(key: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{key}={value}\n")
    log(f"output {key}={value}")


def write(rel: str, obj) -> None:
    p = DATA / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def classify(msg: str) -> str:
    m = msg.lower()
    if "cloudflare" in m or "blocked" in m or "403" in m or "challenge" in m:
        return "blocked"
    if "timed out" in m or "timeout" in m:
        return "timeout"
    if "network" in m or "tunnel" in m or "connect" in m or "dns" in m:
        return "network"
    return "error"


def idx(args: list[str], out: str | None, source: str):
    """Jalankan `idx -o json <args>`. Kembalikan envelope JSON atau None bila gagal."""
    cmd = IDX_CMD + ["-o", "json"] + args
    shown = "idx -o json " + " ".join(args)
    if source_down(source):
        msg = f"dilewati: {SKIP_AFTER} panggilan terakhir ke {source} semuanya gagal"
        ERRORS.append({"file": out, "command": shown, "source": source, "exit_code": None,
                       "kind": "skipped", "message": msg, "seconds": 0})
        if out:
            write(out, {"error": {"message": msg, "command": shown}, "data": None})
        log(f"LEWATI {shown}")
        return None
    time.sleep(DELAY)
    t0 = time.time()
    env = dict(os.environ, NO_COLOR="1")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, env=env)
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired:
        stdout, stderr, code = "", f"timeout setelah {TIMEOUT} detik", -1
    except Exception as exc:  # noqa: BLE001
        stdout, stderr, code = "", f"{type(exc).__name__}: {exc}", -1
    dur = round(time.time() - t0, 1)

    env_json = None
    if stdout.strip():
        try:
            env_json = json.loads(stdout)
        except json.JSONDecodeError:
            env_json = None

    if env_json is None and stderr.strip().startswith("{"):
        try:  # idx menulis envelope error ke stderr
            env_json = json.loads(stderr)
        except json.JSONDecodeError:
            pass

    err_msg = None
    if isinstance(env_json, dict) and "error" in env_json:
        e = env_json["error"]
        err_msg = e.get("message") if isinstance(e, dict) else str(e)
    elif code != 0 or env_json is None:
        err_msg = (stderr.strip() or stdout.strip() or f"exit {code}")[-800:]

    if err_msg:
        ERRORS.append({
            "file": out, "command": shown, "source": source, "exit_code": code,
            "kind": classify(err_msg), "message": err_msg[:800], "seconds": dur,
        })
        SOURCES.setdefault(source, []).append(False)
        if out:
            write(out, {"error": {"message": err_msg[:800], "command": shown}, "data": None})
        log(f"GAGAL ({dur}s) {shown}: {err_msg[:160]}")
        return None

    SOURCES.setdefault(source, []).append(True)
    if out:
        write(out, env_json)
    log(f"ok ({dur}s) {shown}")
    return env_json


def data_of(env):
    return env.get("data") if isinstance(env, dict) else None


def is_plain_stock(sym: str) -> bool:
    """Saham biasa 4 huruf; buang waran (-W), right (-R) dan kode turunan lain."""
    s = sym.upper().removesuffix(".JK")
    return bool(re.fullmatch(r"[A-Z]{4}", s))


def norm(sym: str) -> str:
    return sym.upper().removesuffix(".JK")


def candles(env) -> list[dict]:
    d = data_of(env)
    if isinstance(d, list):  # beberapa simbol -> ambil yang pertama
        d = d[0] if d else None
    return (d or {}).get("candles") or []


def cdate(c: dict) -> str:
    t = str(c.get("time", ""))
    return t[:10]


# --------------------------------------------------------------------------- #

def step_holiday() -> bool:
    env = idx(["market", "holidays", "--upcoming"], "holiday.json", "bundled")
    d = data_of(env) or {}
    if env is None:
        # Fallback: anggap hari bursa bila Senin–Jumat (kalender bundled seharusnya tak pernah gagal).
        wd = datetime.strptime(TODAY, "%Y-%m-%d").weekday()
        trading = wd < 5
        write("holiday.json", {"fallback": True, "today": TODAY, "today_is_trading_day": trading})
        return trading
    if d.get("today") and d.get("today") != TODAY:
        log(f"peringatan: tanggal idx {d.get('today')} != {TODAY}")
    return bool(d.get("today_is_trading_day"))


def step_market() -> dict | None:
    idx(["stocks", "quote", "^JKSE"], "ihsg.json", "yahoo")
    idx(["market", "indices"], "indices.json", "idx.co.id")
    idx(["stocks", "quote", ",".join(BLUECHIP)], "bluechip.json", "yahoo")
    idx(["stocks", "history", "^JKSE", "--period", "3mo"], "ihsg_history.json", "yahoo")
    if idx(["market", "foreign", "--top", "15"], "market_foreign.json", "idx.co.id") is None:
        idx(["market", "foreign", "--top", "15", "--source", "ipot"], "market_foreign.json", "ipot")
    idx(["stocks", "news", "--limit", "40"], "news_market.json", "news")
    idx(["market", "calendar", "--days", "21"], "calendar.json", "idx.co.id")
    # Overview satu kali: sumber gainers + most active.
    return idx(["market", "overview", "--top", "80", "--min-mcap", "0"], "market_overview.json", "yahoo")


def step_gainers(overview) -> list[dict]:
    rows: list[dict] = []
    src = None
    d = data_of(overview) or {}
    if d.get("gainers"):
        src = "market overview (--min-mcap 0, Yahoo batch quote)"
        for r in d["gainers"]:
            rows.append({
                "symbol": norm(r["symbol"]), "name": r.get("name"), "price": r.get("price"),
                "change": r.get("change"), "change_pct": r.get("change_pct"),
                "volume": r.get("volume"), "value": r.get("value"), "market_cap": r.get("market_cap"),
            })
    else:
        env = idx(["stocks", "screen", "-f", "chg>0", "--sort", "chg", "--desc", "--limit", "80"],
                  "_screen_gainers.json", "yahoo")
        sd = data_of(env) or {}
        if sd.get("rows"):
            src = "stocks screen -f chg>0 --sort chg (nilai transaksi dari stocks quote)"
            for r in sd["rows"]:
                rows.append({"symbol": norm(r["symbol"]), "name": r.get("name"), "price": r.get("price"),
                             "change_pct": r.get("change_pct"), "market_cap": r.get("market_cap"),
                             "volume": None, "value": None})
    rows = [r for r in rows if is_plain_stock(r["symbol"]) and (r.get("change_pct") or 0) > 0]
    rows.sort(key=lambda r: r.get("change_pct") or 0, reverse=True)
    top = rows[:N_GAINERS]

    # Lengkapi nilai transaksi bila belum ada.
    missing = [r["symbol"] for r in top if r.get("value") is None]
    if missing:
        env = idx(["stocks", "quote", ",".join(missing)], "_gainers_quotes.json", "yahoo")
        qd = data_of(env) or []
        by = {norm(q["symbol"]): q for q in qd if isinstance(q, dict)}
        for r in top:
            q = by.get(r["symbol"])
            if q and q.get("price") is not None and q.get("volume") is not None:
                r["volume"] = q["volume"]
                r["value"] = q["price"] * q["volume"]
    for r in top:
        v = r.get("value")
        r["value_billion_idr"] = round(v / 1e9, 2) if isinstance(v, (int, float)) else None
        r["illiquid_lt_1b"] = (v is not None and v < MIN_VALUE)
    write("gainers.json", {"date": TODAY, "source": src, "count": len(top),
                           "excluded": "waran/right/kode non-saham dibuang (hanya kode 4 huruf)",
                           "gainers": top})
    return top


def step_stock(sym: str, base: str, *, full: bool) -> dict:
    """full=True untuk top gainer; full=False untuk kandidat koreksi."""
    out = {}
    idx(["stocks", "quote", sym], f"{base}/quote.json", "yahoo")
    if full:
        idx(["stocks", "technical", sym, "--period", "1y"], f"{base}/technical.json", "yahoo")
    out["history"] = idx(["stocks", "history", sym, "--period", "3mo"], f"{base}/history.json", "yahoo")
    out["broker_today"] = idx(["broker", sym, "--date", TODAY, "--board", "regular", "--source", "ipot"],
                              f"{base}/broker_today.json", "ipot")
    if full:
        idx(["bandar", "detect", sym, "--period", "1w", "--source", "ipot"], f"{base}/bandar_1w.json", "ipot")
    idx(["stocks", "news", sym, "--limit", "15"], f"{base}/news.json", "news")
    if full:
        idx(["stocks", "actions", sym], f"{base}/actions.json", "ipot")
    return out


def find_up_day(cs: list[dict]) -> dict | None:
    """Cari hari naik terakhir sebelum hari ini (maks 3 sesi ke belakang) + jumlah hari merah."""
    if len(cs) < 3:
        return None
    today_idx = len(cs) - 1
    if cdate(cs[-1]) != TODAY:
        return {"note": f"candle terakhir {cdate(cs[-1])} bukan hari ini ({TODAY})"}
    red_days = 0
    for i in range(today_idx, max(today_idx - 4, 0), -1):
        c, p = cs[i], cs[i - 1]
        if i < today_idx and (c.get("close") or 0) > (p.get("close") or 0):
            chg = (c["close"] / p["close"] - 1) * 100 if p.get("close") else None
            return {"up_date": cdate(c), "up_change_pct": round(chg, 2) if chg is not None else None,
                    "up_open": c.get("open"), "up_high": c.get("high"), "up_low": c.get("low"),
                    "up_close": c.get("close"), "up_volume": c.get("volume"),
                    "red_days_since": red_days}
        if (c.get("close") or 0) <= (p.get("close") or 0):
            red_days += 1
    return None


def step_koreksi(gainer_syms: set[str]) -> None:
    env = idx(["stocks", "screen", "-f", "ret1w>15,chg<=0,chg>=-7", "--returns",
               "--sort", "ret1w", "--desc", "--limit", "150"], "koreksi/_screen.json", "yahoo+msn")
    rows = (data_of(env) or {}).get("rows") or []
    rows = [r for r in rows if is_plain_stock(r["symbol"]) and norm(r["symbol"]) not in gainer_syms]

    # Nilai transaksi hari ini = harga × volume dari quote (batch per 40 kode).
    by: dict[str, dict] = {}
    syms = [norm(r["symbol"]) for r in rows]
    for i in range(0, len(syms), 40):
        qenv = idx(["stocks", "quote", ",".join(syms[i:i + 40])], None, "yahoo")
        for q in data_of(qenv) or []:
            if isinstance(q, dict):
                by[norm(q["symbol"])] = q

    cands = []
    for r in rows:
        s = norm(r["symbol"])
        q = by.get(s) or {}
        price, vol = q.get("price", r.get("price")), q.get("volume")
        value = price * vol if price is not None and vol is not None else None
        if value is None or value <= MIN_VALUE:
            continue
        cands.append({"symbol": s, "name": r.get("name"), "price": price,
                      "change_pct_today": q.get("change_pct", r.get("change_pct")),
                      "return_1w_pct": r.get("return_1w_pct"), "volume_today": vol,
                      "value_today": value, "value_billion_idr": round(value / 1e9, 2)})
    cands.sort(key=lambda c: c["value_today"], reverse=True)
    cands = cands[:KOREKSI_MAX]

    for c in cands:
        s = c["symbol"]
        base = f"koreksi/{s}"
        res = step_stock(s, base, full=False)
        up = find_up_day(candles(res["history"]))
        c["up_day"] = up
        if up and up.get("up_date"):
            idx(["broker", s, "--date", up["up_date"], "--board", "regular", "--source", "ipot"],
                f"{base}/broker_upday.json", "ipot")
    write("koreksi/candidates.json", {
        "date": TODAY,
        "rule": "return 1 minggu > 15%, hari ini 0 s/d -7%, nilai transaksi > Rp1 miliar, "
                "bukan top gainer hari ini; maks 8, nilai terbesar dulu",
        "screened": len(rows), "count": len(cands), "candidates": cands,
    })


def broker_date_check(top: list[dict]) -> dict:
    """Cek apakah broker summary IPOT sudah memuat sesi hari ini."""
    seen = []
    for r in top[:5]:
        p = DATA / "stocks" / r["symbol"] / "broker_today.json"
        try:
            d = json.loads(p.read_text())
            dd = d.get("data")
            dd = dd[0] if isinstance(dd, list) and dd else dd
            if isinstance(dd, dict):
                seen.append({"symbol": r["symbol"], "from": dd.get("from"), "to": dd.get("to"),
                             "total_value": dd.get("total_value")})
            else:
                seen.append({"symbol": r["symbol"], "error": (d.get("error") or {}).get("message")})
        except Exception as exc:  # noqa: BLE001
            seen.append({"symbol": r["symbol"], "error": str(exc)})
    ok = [s for s in seen if s.get("to") == TODAY or s.get("from") == TODAY]
    return {"today": TODAY, "checked": seen, "ipot_has_today": bool(ok),
            "collected_at_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S")}


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    log(f"tanggal laporan {TODAY}, IDX_CMD={' '.join(IDX_CMD)}")
    try:
        trading = step_holiday()
        set_output("trading", "true" if trading else "false")
        if not trading:
            log("hari ini bukan hari bursa — berhenti")
            return 0

        overview = step_market()
        top = step_gainers(overview)
        if not top:
            set_output("fatal", "daftar top gainer kosong (Yahoo/IDX tidak bisa diakses?)")
            return 2

        for r in top:
            step_stock(r["symbol"], f"stocks/{r['symbol']}", full=True)

        try:
            step_koreksi({r["symbol"] for r in top})
        except Exception as exc:  # noqa: BLE001
            ERRORS.append({"file": "koreksi/", "command": "pemindai koreksi", "source": "script",
                           "kind": "error", "message": f"{type(exc).__name__}: {exc}"})
            write("koreksi/candidates.json", {"date": TODAY, "count": 0, "candidates": [],
                                              "error": str(exc)})
        write("_broker_check.json", broker_date_check(top))
        return 0
    except Exception as exc:  # noqa: BLE001
        set_output("fatal", f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300])
        return 2
    finally:
        write("_errors.json", ERRORS)
        summary = {k: {"ok": sum(v), "gagal": len(v) - sum(v)} for k, v in SOURCES.items()}
        write("_sources.json", {"date": TODAY, "per_source": summary})
        log(f"ringkasan sumber: {json.dumps(summary)}; error: {len(ERRORS)}")


if __name__ == "__main__":
    sys.exit(main())
