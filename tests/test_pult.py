"""Tests für das Pult. Mit dem Python von Hermes aufrufen (die Plugin-Module brauchen dessen Pakete):

    ~/.hermes/hermes-agent/.venv/bin/python tests/test_pult.py

Läuft gegen einen leeren Vault und einen leeren Zustandsordner im Temp-Ordner; Life-Mind bleibt unberührt,
und es geht nichts an ChatGPT (ohne Hermes-Umgebung gibt es keinen Modellzugang).
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

VAULT = Path(tempfile.mkdtemp())
os.environ["MARKUS_VAULT"] = str(VAULT)
os.environ["MARKUS_ZUSTAND"] = tempfile.mkdtemp()
os.environ["PULT_SCHLUESSEL"] = str(Path(tempfile.mkdtemp()) / "schluessel")
os.environ["PULT_ADRESSE"] = "127.0.0.1"
os.environ["PULT_PORT"] = "0"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import ablaeufe  # noqa: E402
import pult  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

FEHLER = []


def pruefe(bedingung, text):
    if not bedingung:
        FEHLER.append(text)
        print("FEHLER:", text)


class OhneUmleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OEFFNER = urllib.request.build_opener(OhneUmleitung)


def anfrage(pfad, daten=None, keks=None, kennung=True):
    kopf = {}
    if keks:
        kopf["Cookie"] = f"pult={keks}"
    if daten is not None:
        kopf["Content-Type"] = "application/json"
        if kennung:
            kopf["X-Pult"] = "1"
    roh = json.dumps(daten).encode() if daten is not None else None
    req = urllib.request.Request(BASIS + pfad, data=roh, headers=kopf, method="POST" if daten is not None else "GET")
    try:
        with OEFFNER.open(req, timeout=10) as antwort:
            return antwort.status, dict(antwort.headers), antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, dict(fehler.headers), fehler.read()


def warte_auf(keks, bedingung, sekunden=10):
    ende = time.time() + sekunden
    while time.time() < ende:
        lauf = json.loads(anfrage("/api/lauf", keks=keks)[2])["lauf"]
        if lauf and bedingung(lauf):
            return lauf
        time.sleep(0.05)
    return None


server = ThreadingHTTPServer(("127.0.0.1", 0), pult.Anfrage)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{server.server_address[1]}"
K = pult.schluessel()


def test_zugang():
    pruefe(anfrage("/api/uebersicht")[0] == 401, "Ohne Schlüssel keine Daten")
    pruefe(anfrage("/api/uebersicht", keks="falsch")[0] == 401, "Falscher Schlüssel im Cookie")
    pruefe(anfrage("/?k=falsch")[0] == 403, "Falscher Schlüssel in der Adresse")
    status, kopf, _ = anfrage(f"/?k={K}")
    pruefe(status == 303 and f"pult={K}" in kopf.get("Set-Cookie", "") and "HttpOnly" in kopf.get("Set-Cookie", "")
           and kopf.get("Location") == "/", f"Erster Aufruf setzt Cookie: {status} {kopf}")
    pruefe(anfrage("/api/uebersicht", keks=K)[0] == 200, "Mit Cookie Daten")
    pruefe(anfrage("/api/start", {"ablauf": "haltung-neu"}, keks=K, kennung=False)[0] == 400, "POST ohne Kennung")
    pruefe(anfrage("/api/anmelden", {"schluessel": "falsch"})[0] == 403, "Anmelden mit falschem Schlüssel")
    status, kopf, _ = anfrage("/api/anmelden", {"schluessel": K})
    pruefe(status == 200 and f"pult={K}" in kopf.get("Set-Cookie", ""), "Anmelden setzt Cookie")
    pruefe(anfrage("/../server/pult.py")[0] == 404 and anfrage("/%2e%2e/server/pult.py")[0] == 404, "Kein Pfad hinaus")
    status, kopf, roh = anfrage("/")
    pruefe(status == 200 and b"Hermes-Pult" in roh and "Content-Security-Policy" in kopf, "Startseite")
    pruefe(json.loads(anfrage("/manifest.webmanifest")[2])["start_url"] == "/", "Manifest ohne Schlüssel")
    pruefe(json.loads(anfrage("/manifest.webmanifest", keks=K)[2])["start_url"] == f"/?k={K}", "Manifest mit Schlüssel")
    pruefe(Path(os.environ["PULT_SCHLUESSEL"]).stat().st_mode & 0o077 == 0, "Schlüsseldatei nur für den Benutzer")


def test_ablauf():
    liste = json.loads(anfrage("/api/ablaeufe", keks=K)[2])["ablaeufe"]
    pruefe({"lernen", "haltung", "bibliothek", "buch", "deutung", "frage"} <= {a["name"] for a in liste}, "Abläufe")
    pruefe(isinstance(json.loads(anfrage("/api/uebersicht", keks=K)[2])["punkte"], list), "Übersicht")
    status, _, roh = anfrage("/api/start", {"ablauf": "haltung-neu"}, keks=K)
    pruefe(status == 200, f"Start: {roh[:200]}")
    lauf = warte_auf(K, lambda l: l["frage"])
    pruefe(lauf and lauf["frage"]["wahl"] is None and "beachten" in lauf["frage"]["text"], f"Erste Frage: {lauf}")
    pruefe(anfrage("/api/start", {"ablauf": "lernen"}, keks=K)[0] == 409, "Nur ein Ablauf zur Zeit")
    pruefe(anfrage("/api/antwort", {"frage": "alt", "antwort": "x"}, keks=K)[0] == 409, "Veraltete Frage abgelehnt")
    anfrage("/api/antwort", {"frage": lauf["frage"]["id"], "antwort": "Eine Figur ist nicht die Autorin."}, keks=K)
    lauf = warte_auf(K, lambda l: l["frage"] and l["frage"]["wahl"])
    pruefe(lauf and "Lokal behalten" in lauf["frage"]["wahl"], f"Freigabe-Frage: {lauf}")
    anfrage("/api/antwort", {"frage": lauf["frage"]["id"], "antwort": "Lokal behalten"}, keks=K)
    lauf = warte_auf(K, lambda l: l["fertig"])
    pruefe(lauf and "lokal" in lauf["ergebnis"] and not lauf["fehler"], f"Ergebnis: {lauf}")
    arten = [m["art"] for m in lauf["meldungen"]]
    pruefe(arten.count("antwort") == 2 and "meldung" in arten, f"Verlauf: {arten}")
    dateien = list((VAULT / "05_Reflexionen" / "lesehaltungen").glob("*.md"))
    pruefe(len(dateien) == 1 and "freigabe: lokal" in dateien[0].read_text(encoding="utf-8"), "Notiz lokal gespeichert")


def test_abbrechen():
    anfrage("/api/start", {"ablauf": "haltung-neu"}, keks=K)
    pruefe(warte_auf(K, lambda l: l["frage"]) is not None, "Frage offen")
    anfrage("/api/abbrechen", {}, keks=K)
    lauf = warte_auf(K, lambda l: l["fertig"])
    pruefe(lauf and "Nichts gespeichert" in lauf["ergebnis"] and lauf["meldungen"][-1]["text"] == "(abgebrochen)",
           f"Abbrechen: {lauf}")


def test_nur_im_chat():
    lauf = pult.Lauf("frage", lambda d: "")
    gesehen = {}

    def antworten():
        while not lauf.frage:
            time.sleep(0.01)
        gesehen.update(lauf.frage)
        lauf.antworten(lauf.frage["id"], "Später")
    threading.Thread(target=antworten).start()
    pruefe(lauf.fragen("Frage?", ["Lokal beantworten", "Mit ChatGPT vertiefen", "Später"]) == "Später", "Antwort")
    pruefe(gesehen["wahl"] == ["Lokal beantworten", "Später"] and "geht im Chat" in gesehen["text"], f"Filter: {gesehen}")


if __name__ == "__main__":
    for test in (test_zugang, test_ablauf, test_abbrechen, test_nur_im_chat):
        test()
    server.shutdown()
    print("OK" if not FEHLER else f"{len(FEHLER)} Fehler")
    sys.exit(1 if FEHLER else 0)
