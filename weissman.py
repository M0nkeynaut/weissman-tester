#!/usr/bin/env python3
"""Weissman-Tester: misst den Weissman-Score verschiedener Kompressionsverfahren.

Der Weissman-Score stammt aus der Serie "Silicon Valley" (HBO). Er wurde von
Tsachy Weissman und Vinith Misra (Stanford) für die Serie entworfen:

    W = alpha * (r / r_ref) * (log T_ref / log T)

r ist die Kompressionsrate (Originalgrösse / gepackte Grösse), T die Zeit zum
Packen. "_ref" steht für das Vergleichsverfahren, hier gzip Stufe 6.
alpha ist 1, damit gzip -6 genau 1,0 Punkte bekommt.

Aufruf:
    python weissman.py                 startet die Weboberfläche im Browser
    python weissman.py DATEI [...]     testet Dateien direkt im Terminal
    python weissman.py --port 9000     andere Portnummer
    python weissman.py --host 0.0.0.0  im Netz erreichbar (z. B. im LXC-Container)
"""

from __future__ import annotations

import argparse
import bz2
import gzip
import json
import lzma
import math
import os
import random
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import unquote

# Optionale Verfahren: zstd ist ab Python 3.14 eingebaut, brotli ist ein Zusatzpaket.
try:
    from compression import zstd  # type: ignore[import-not-found]
except ImportError:
    zstd = None

try:
    import brotli  # type: ignore[import-not-found]
except ImportError:
    brotli = None


STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_UPLOAD = 512 * 1024 * 1024    # grösste Datei, die die Weboberfläche annimmt
SLOW_LIMIT = 64 * 1024 * 1024     # ab dieser Grösse werden sehr langsame Verfahren übersprungen
MIN_MEASURE = 0.25                # so lange (s) wird mindestens gemessen, kleine Dateien also mehrfach gepackt
MAX_REPEATS = 200
MIN_TIME_US = 10.0                # Untergrenze für T, damit log(T) nicht gegen 0 läuft

# Werte aus der Serie, als Vergleichsmarken in der Oberfläche
SHOW_MARKS = {"Hooli Nucleus": 2.89, "Pied Piper (Middle-out)": 5.2}


@dataclass(frozen=True)
class Codec:
    """Ein Kompressionsverfahren mit fester Stufe."""

    key: str
    name: str
    pack: Callable[[bytes], bytes]
    unpack: Callable[[bytes], bytes]
    slow: bool = False


def _codecs() -> list[Codec]:
    """Liefert alle Verfahren, die auf diesem Rechner verfügbar sind."""
    codecs = [
        Codec("gzip1", "gzip -1", lambda d: gzip.compress(d, 1, mtime=0), gzip.decompress),
        Codec("gzip6", "gzip -6 (Referenz)", lambda d: gzip.compress(d, 6, mtime=0), gzip.decompress),
        Codec("gzip9", "gzip -9", lambda d: gzip.compress(d, 9, mtime=0), gzip.decompress),
        Codec("bzip2", "bzip2 -9", lambda d: bz2.compress(d, 9), bz2.decompress),
        Codec("xz6", "xz -6", lambda d: lzma.compress(d, preset=6), lzma.decompress),
        Codec("xz9e", "xz -9e", lambda d: lzma.compress(d, preset=9 | lzma.PRESET_EXTREME),
              lzma.decompress, slow=True),
    ]
    if zstd is not None:
        codecs += [
            Codec("zstd3", "zstd -3", lambda d: zstd.compress(d, level=3), zstd.decompress),
            Codec("zstd19", "zstd -19", lambda d: zstd.compress(d, level=19), zstd.decompress, slow=True),
        ]
    if brotli is not None:
        codecs += [
            Codec("brotli5", "brotli -5", lambda d: brotli.compress(d, quality=5), brotli.decompress),
            Codec("brotli11", "brotli -11", lambda d: brotli.compress(d, quality=11), brotli.decompress,
                  slow=True),
        ]
    return codecs


CODECS = _codecs()
REFERENCE = "gzip6"


def _measure(func: Callable[[bytes], bytes], data: bytes) -> tuple[bytes, float]:
    """Führt func so oft aus, bis MIN_MEASURE Sekunden erreicht sind.

    Gibt das Ergebnis und die durchschnittliche Zeit pro Durchlauf in Mikrosekunden zurück.
    """
    runs = 0
    start = time.perf_counter()
    while True:
        result = func(data)
        runs += 1
        elapsed = time.perf_counter() - start
        if elapsed >= MIN_MEASURE or runs >= MAX_REPEATS:
            return result, elapsed / runs * 1_000_000


def weissman(ratio: float, time_us: float, ref_ratio: float, ref_time_us: float, alpha: float = 1.0) -> float:
    """Berechnet den Weissman-Score nach der Formel aus der Serie."""
    t = max(time_us, MIN_TIME_US)
    t_ref = max(ref_time_us, MIN_TIME_US)
    return alpha * (ratio / ref_ratio) * (math.log(t_ref) / math.log(t))


def run_test(data: bytes, name: str = "Datei") -> dict:
    """Testet alle Verfahren mit den gegebenen Daten und liefert das Ergebnis als dict."""
    if not data:
        raise ValueError("Die Datei ist leer, da gibt es nichts zu packen.")

    rows = []
    skipped = []
    for codec in CODECS:
        if codec.slow and len(data) > SLOW_LIMIT:
            skipped.append(codec.name)
            continue
        packed, pack_us = _measure(codec.pack, data)
        unpacked, unpack_us = _measure(codec.unpack, packed)
        rows.append({
            "key": codec.key,
            "name": codec.name,
            "size": len(packed),
            "ratio": len(data) / len(packed),
            "pack_us": pack_us,
            "unpack_us": unpack_us,
            "pack_mbs": len(data) / pack_us,      # Bytes pro Mikrosekunde = MB/s
            "unpack_mbs": len(data) / unpack_us,
            "ok": unpacked == data,
        })

    ref = next(r for r in rows if r["key"] == REFERENCE)
    for row in rows:
        row["score"] = weissman(row["ratio"], row["pack_us"], ref["ratio"], ref["pack_us"])
    rows.sort(key=lambda r: r["score"], reverse=True)

    return {
        "name": name,
        "original": len(data),
        "reference": ref["name"],
        "results": rows,
        "skipped": skipped,
        "marks": SHOW_MARKS,
    }


# ---------------------------------------------------------------------------
# Testdaten zum Ausprobieren ohne eigene Datei
# ---------------------------------------------------------------------------

_WORDS = ("middle out kompression algorithmus daten server cloud start-up "
          "investor pitch hooli pied piper garage code bug release score "
          "rechenzentrum netzwerk app plattform").split()


def sample_data(kind: str) -> tuple[str, bytes]:
    """Erzeugt Testdaten. kind: text, log, random, zeros."""
    rnd = random.Random(42)
    size = 4 * 1024 * 1024
    if kind == "text":
        words = (rnd.choice(_WORDS) for _ in range(size // 7))
        return "Fliesstext (4 MB)", " ".join(words).encode()[:size]
    if kind == "log":
        lines = []
        total = 0
        while total < size:
            line = (f"2026-12-11 {rnd.randint(0, 23):02d}:{rnd.randint(0, 59):02d}:{rnd.randint(0, 59):02d} "
                    f"{rnd.choice(['INFO', 'INFO', 'INFO', 'WARN', 'ERROR'])} "
                    f"srv-{rnd.randint(1, 8)} {rnd.choice(_WORDS)} {rnd.randint(0, 99999)}\n")
            lines.append(line)
            total += len(line)
        return "Server-Logdatei (4 MB)", "".join(lines).encode()[:size]
    if kind == "random":
        return "Zufallsdaten (4 MB)", rnd.randbytes(size)
    if kind == "zeros":
        return "Nur Nullen (4 MB)", bytes(size)
    raise ValueError(f"Unbekannte Testdaten: {kind}")


# ---------------------------------------------------------------------------
# Weboberfläche
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    """Liefert die Oberfläche aus static/ und beantwortet die Test-Anfragen."""

    server_version = "WeissmanTester/1.0"
    # Nur ein Test gleichzeitig, sonst verfälschen sich die Zeitmessungen gegenseitig
    lock = threading.Lock()

    def log_message(self, fmt: str, *args) -> None:  # leiser als die Vorgabe
        pass

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, (STATIC_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/info":
            self._json(HTTPStatus.OK, {"codecs": [c.name for c in CODECS], "max_upload": MAX_UPLOAD})
        else:
            self._send(HTTPStatus.NOT_FOUND, b"Nicht gefunden", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        try:
            if self.path == "/api/test":
                length = int(self.headers.get("Content-Length", "0"))
                if length > MAX_UPLOAD:
                    raise ValueError(f"Die Datei ist grösser als {MAX_UPLOAD // 1024 // 1024} MB.")
                data = self.rfile.read(length)
                # Dateiname kommt URL-kodiert, damit Umlaute im Header ankommen
                name = unquote(self.headers.get("X-Filename", "Datei"))
            elif self.path.startswith("/api/sample/"):
                name, data = sample_data(self.path.rsplit("/", 1)[-1])
            else:
                self._send(HTTPStatus.NOT_FOUND, b"Nicht gefunden", "text/plain; charset=utf-8")
                return
            with self.lock:
                result = run_test(data, name)
            self._json(HTTPStatus.OK, result)
        except ValueError as err:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(err)})


def serve(host: str, port: int, open_browser: bool) -> None:
    """Startet den Webserver. Standard ist nur dieser Rechner (127.0.0.1)."""
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}/"
    print(f"Weissman-Tester läuft auf {url}  (Beenden mit Strg+C)")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBeendet.")


# ---------------------------------------------------------------------------
# Terminal
# ---------------------------------------------------------------------------

def _fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def print_result(result: dict) -> None:
    """Gibt ein Ergebnis als Tabelle im Terminal aus."""
    print(f"\n{result['name']}  ({_fmt_size(result['original'])}), Referenz: {result['reference']}")
    print(f"{'Verfahren':<20}{'Grösse':>11}{'Rate':>12}{'Packen':>12}{'Entpacken':>12}{'Weissman':>10}")
    for r in result["results"]:
        flag = "" if r["ok"] else "  FEHLER beim Entpacken!"
        print(f"{r['name']:<20}{_fmt_size(r['size']):>11}{r['ratio']:>11.2f}x"
              f"{r['pack_mbs']:>8.1f} MB/s{r['unpack_mbs']:>8.1f} MB/s{r['score']:>10.3f}{flag}")
    if result["skipped"]:
        print(f"Übersprungen (Datei zu gross): {', '.join(result['skipped'])}")
    best = result["results"][0]
    print(f"Sieger: {best['name']} mit {best['score']:.3f}. Pied Piper hatte 5,2.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Weissman-Score wie in 'Silicon Valley' messen.")
    parser.add_argument("dateien", nargs="*", help="Dateien direkt im Terminal testen")
    parser.add_argument("--port", type=int, default=8752, help="Port der Weboberfläche (Standard 8752)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Adresse, auf der der Server lauscht (Standard 127.0.0.1, für das Netz 0.0.0.0)")
    parser.add_argument("--kein-browser", action="store_true", help="Browser nicht automatisch öffnen")
    args = parser.parse_args()

    if args.dateien:
        for path in args.dateien:
            data = Path(path).read_bytes()
            print_result(run_test(data, os.path.basename(path)))
    else:
        serve(args.host, args.port, not args.kein_browser)


if __name__ == "__main__":
    sys.exit(main())
