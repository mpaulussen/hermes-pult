"""Hermes-Pult: ein kleiner Server auf dem Mac, der die Bedienabläufe als Web-App anbietet.

Start über start.sh (dort steht, mit welchem Python und welchem Hermes-Profil). Zugang nur mit Schlüssel:
Der erste Aufruf mit ?k=<Schlüssel> setzt ein Cookie; ohne gültigen Schlüssel gibt es keine Daten.
Anfragen werden ohne Inhalt und ohne Schlüssel protokolliert.
"""
import hmac
import json
import os
import queue
import secrets
import socket
import sys
import threading
import traceback
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ablaeufe  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "web"
SCHLUESSEL_DATEI = Path(os.environ.get("PULT_SCHLUESSEL", "~/.config/hermes-pult/schluessel")).expanduser()
PORT = int(os.environ.get("PULT_PORT", "8765"))
ADRESSE = os.environ.get("PULT_ADRESSE", "0.0.0.0")  # 127.0.0.1: nur auf dem Mac erreichbar
ANTWORT_FRIST = 30 * 60  # so lange wartet eine Frage, dann gilt sie als abgebrochen
COOKIE = "pult"
TYPEN = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".webmanifest": "application/manifest+json"}


def schluessel() -> str:
    """Der Zugangsschlüssel; beim ersten Start erzeugt, nur für den Benutzer lesbar."""
    try:
        wert = SCHLUESSEL_DATEI.read_text(encoding="utf-8").strip()
        if len(wert) >= 24:
            return wert
    except OSError:
        pass
    wert = secrets.token_urlsafe(24)
    SCHLUESSEL_DATEI.parent.mkdir(parents=True, exist_ok=True)
    SCHLUESSEL_DATEI.write_text(wert + "\n", encoding="utf-8")
    SCHLUESSEL_DATEI.chmod(0o600)
    return wert


class Lauf:
    """Ein laufender Ablauf. Seine Fragen warten, bis der Browser antwortet."""

    def __init__(self, name: str, fn):
        self.id = uuid.uuid4().hex[:10]
        self.name = name
        self.titel = ablaeufe.ABLAEUFE[name][0]
        self.meldungen = []
        self.frage = None
        self.ergebnis = ""
        self.fehler = ""
        self.fertig = False
        self.stand = 0
        self._antworten = queue.Queue(maxsize=1)
        self._sperre = threading.Lock()
        self._fn = fn

    def _geaendert(self):
        self.stand += 1

    def zeige(self, text):
        with self._sperre:
            self.meldungen.append({"art": "meldung", "text": str(text)})
            self._geaendert()

    def fragen(self, text, wahl):
        wahl = list(wahl) if wahl else None
        if wahl and ablaeufe.NUR_IM_CHAT.intersection(wahl):
            wahl = [w for w in wahl if w not in ablaeufe.NUR_IM_CHAT]
            text = f"{text}\n\n(„Mit ChatGPT vertiefen“ geht im Chat: dort /frage.)"
        frage_id = uuid.uuid4().hex[:10]
        with self._sperre:
            self.frage = {"id": frage_id, "text": str(text), "wahl": wahl}
            self._geaendert()
        try:
            antwort = self._antworten.get(timeout=ANTWORT_FRIST)
        except queue.Empty:
            antwort = None
        with self._sperre:
            self.frage = None
            self.meldungen.append({"art": "frage", "text": str(text)})
            self.meldungen.append({"art": "antwort", "text": "(abgebrochen)" if antwort is None
                                   else (antwort if antwort.strip() else "(übersprungen)")})
            self._geaendert()
        return antwort

    def antworten(self, frage_id, antwort) -> bool:
        with self._sperre:
            if not self.frage or self.frage["id"] != frage_id:
                return False
        try:
            self._antworten.put_nowait(antwort)
            return True
        except queue.Full:
            return False

    def abbrechen(self):
        with self._sperre:
            offen = self.frage is not None
        if offen:
            try:
                self._antworten.put_nowait(None)
            except queue.Full:
                pass

    def starten(self):
        threading.Thread(target=self._ausfuehren, daemon=True, name=f"pult-{self.name}").start()

    def _ausfuehren(self):
        try:
            dialog = ablaeufe.modul("bedienung").Dialog(self.fragen, self.zeige)
            ergebnis = self._fn(dialog)
            if isinstance(ergebnis, tuple):
                ergebnis = ergebnis[0]
            self.ergebnis = str(ergebnis or "")
        except Exception as fehler:
            self.fehler = f"Der Ablauf ist abgebrochen ({type(fehler).__name__})."
            traceback.print_exc(file=sys.stderr)
        with self._sperre:
            self.fertig = True
            self.frage = None
            self._geaendert()

    def zustand(self) -> dict:
        with self._sperre:
            return {"id": self.id, "name": self.name, "titel": self.titel, "meldungen": list(self.meldungen),
                    "frage": self.frage, "ergebnis": self.ergebnis, "fehler": self.fehler, "fertig": self.fertig,
                    "stand": self.stand}


class Pult:
    def __init__(self):
        self.lauf = None
        self.sperre = threading.Lock()

    def starten(self, name: str):
        if name not in ablaeufe.ABLAEUFE:
            return None, "Diesen Ablauf gibt es nicht."
        with self.sperre:
            if self.lauf is not None and not self.lauf.fertig:
                return None, f"Gerade läuft noch „{self.lauf.titel}“. Beende oder brich ihn zuerst ab."
            self.lauf = Lauf(name, ablaeufe.ABLAEUFE[name][3])
            self.lauf.starten()
            return self.lauf, ""


PULT = Pult()


class Anfrage(BaseHTTPRequestHandler):
    server_version = "HermesPult"
    sys_version = ""

    def log_message(self, format, *args):  # ohne Abfrageteil: dort stünde beim ersten Aufruf der Schlüssel
        pfad, status = urlparse(self.path).path, str(args[1]) if len(args) > 1 else ""
        if status == "200" and (pfad == "/api/lauf" or not pfad.startswith("/api/")):
            return  # regelmäßige Abfrage und Dateien: kein Rauschen
        sys.stderr.write(f"{self.command} {pfad} {status}\n")

    # --- Hilfen ---
    def _senden(self, status, daten, typ="application/json; charset=utf-8", kopf=None):
        roh = daten if isinstance(daten, bytes) else json.dumps(daten, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(roh)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                         "style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(roh)

    def _berechtigt(self) -> bool:
        erwartet = schluessel()
        keks = SimpleCookie(self.headers.get("Cookie") or "")
        wert = keks[COOKIE].value if COOKIE in keks else (self.headers.get("X-Pult-Schluessel") or "")
        return bool(wert) and hmac.compare_digest(wert, erwartet)

    def _koerper(self) -> dict:
        try:
            laenge = min(int(self.headers.get("Content-Length") or 0), 200_000)
            return json.loads(self.rfile.read(laenge) or b"{}")
        except (ValueError, OSError):
            return {}

    def _cookie(self, wert: str) -> dict:
        return {"Set-Cookie": f"{COOKIE}={wert}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict"}

    # --- GET ---
    def do_GET(self):
        url = urlparse(self.path)
        k = (parse_qs(url.query).get("k") or [""])[0]
        if k:  # erster Aufruf mit Schlüssel: Cookie setzen und ohne Schlüssel in der Adresse weiter
            if hmac.compare_digest(k, schluessel()):
                return self._senden(303, b"", "text/plain", {**self._cookie(k), "Location": url.path or "/"})
            return self._senden(403, {"fehler": "Falscher Schlüssel."})
        if url.path.startswith("/api/"):
            if not self._berechtigt():
                return self._senden(401, {"fehler": "Schlüssel fehlt."})
            return self._api_get(url.path)
        if url.path == "/manifest.webmanifest":
            return self._manifest()
        return self._datei(url.path)

    def _manifest(self):
        start = "/"
        if self._berechtigt():  # auf dem iPhone hat die Home-Bildschirm-App eigene Cookies: Schlüssel mitgeben
            start = f"/?k={schluessel()}"
        daten = {"name": "Hermes-Pult", "short_name": "Hermes", "start_url": start, "scope": "/",
                 "display": "standalone", "background_color": "#f6f4ef", "theme_color": "#1f4d4a",
                 "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                           {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
                           {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]}
        self._senden(200, json.dumps(daten).encode("utf-8"), TYPEN[".webmanifest"])

    def _datei(self, pfad: str):
        name = "index.html" if pfad in ("", "/") else pfad.lstrip("/")
        ziel = (WEB / name).resolve()
        if WEB.resolve() not in ziel.parents or not ziel.is_file():
            return self._senden(404, {"fehler": "Nicht gefunden."})
        self._senden(200, ziel.read_bytes(), TYPEN.get(ziel.suffix, "application/octet-stream"))

    def _api_get(self, pfad):
        if pfad == "/api/ablaeufe":
            return self._senden(200, {"ablaeufe": [{"name": n, "titel": t, "gruppe": g, "text": b}
                                                   for n, (t, g, b, _) in ablaeufe.ABLAEUFE.items()]})
        if pfad == "/api/uebersicht":
            return self._senden(200, {"punkte": ablaeufe.uebersicht()})
        if pfad == "/api/lauf":
            return self._senden(200, {"lauf": PULT.lauf.zustand() if PULT.lauf else None})
        return self._senden(404, {"fehler": "Nicht gefunden."})

    # --- POST ---
    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/api/anmelden":  # Schlüssel von Hand eingeben (Mac-Dock, neues Gerät)
            k = str(self._koerper().get("schluessel") or "").strip()
            if k and hmac.compare_digest(k, schluessel()):
                return self._senden(200, {"ok": True}, kopf=self._cookie(k))
            return self._senden(403, {"fehler": "Falscher Schlüssel."})
        if not self._berechtigt():
            return self._senden(401, {"fehler": "Schlüssel fehlt."})
        if self.headers.get("X-Pult") != "1":  # eigener Kopf: fremde Seiten können ihn nicht ohne Weiteres setzen
            return self._senden(400, {"fehler": "Anfrage ohne Kennung."})
        daten = self._koerper()
        if url.path == "/api/start":
            lauf, fehler = PULT.starten(str(daten.get("ablauf") or ""))
            if lauf is None:
                return self._senden(409, {"fehler": fehler})
            return self._senden(200, {"lauf": lauf.zustand()})
        if url.path == "/api/antwort":
            lauf = PULT.lauf
            antwort = daten.get("antwort")
            if lauf is None or (antwort is not None and not isinstance(antwort, str)):
                return self._senden(400, {"fehler": "Keine offene Frage."})
            if not lauf.antworten(str(daten.get("frage") or ""), antwort):
                return self._senden(409, {"fehler": "Diese Frage ist nicht mehr offen."})
            return self._senden(200, {"ok": True})
        if url.path == "/api/abbrechen":
            if PULT.lauf is not None:
                PULT.lauf.abbrechen()
            return self._senden(200, {"ok": True})
        return self._senden(404, {"fehler": "Nicht gefunden."})


def adressen() -> list:
    namen = ["localhost"]
    try:
        rechner = socket.gethostname()
        namen.append(rechner if rechner.endswith(".local") else f"{rechner}.local")
    except OSError:
        pass
    return namen


def main():
    wert = schluessel()
    server = ThreadingHTTPServer((ADRESSE, PORT), Anfrage)
    print("Hermes-Pult läuft. Zum ersten Öffnen (der Schlüssel wird danach als Cookie gemerkt):")
    for name in adressen():
        if ADRESSE in ("127.0.0.1", "localhost") and name != "localhost":
            continue
        print(f"  http://{name}:{PORT}/?k={wert}")
    print("Beenden mit Ctrl+C.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
