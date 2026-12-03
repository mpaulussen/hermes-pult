# Hermes-Pult

Eine kleine Web-App für die Bedienabläufe von Hermes (Plugin `markus-affekt`): Lernen, Buch des Tages, Frage des
Tages, Deutungen, Lesehaltungen, Lesenotizen, Bibliothek, Quelle und Einführung. Auf dem Mac liegt sie im Dock, auf
dem iPhone auf dem Home-Bildschirm. Das Gespräch mit Hermes bleibt in `markus chat`.

## Wie es arbeitet

- Ein Server läuft auf dem Mac (`server/pult.py`, nur Python-Standardbibliothek). Er führt dieselben Abläufe aus wie
  die Slash-Befehle im Terminal und reicht deren Fragen als Knöpfe an den Browser weiter. Die Abläufe selbst stehen im
  Plugin, nicht hier.
- Alles bleibt auf dem Mac: Notizen, Gedächtnis, Zustand. Dieses Repository enthält nur Code.
- Ein Modell fragt das Pult nur dort, wo es auch der Befehl im Terminal tut (Vorschläge bei Lesehaltungen und der Frage
  des Tages), über Hermes' eigenen Zugang mit derselben Freigabe-Prüfung und demselben Protokoll.
- Es läuft immer nur ein Ablauf. Er läuft weiter, wenn du die Seite schließt; auf einem anderen Gerät machst du dort
  weiter. Eine offene Frage wartet 30 Minuten, dann gilt sie als abgebrochen.
- „Mit ChatGPT vertiefen“ bei der Frage des Tages gibt es nur im Chat.
- Änderungen am Gedächtnis (Lernen, Einführung) sieht ein laufender Chat erst nach dem nächsten Start.

## Starten

```sh
./start.sh
```

Das Skript nimmt Hermes' eigenes Python (unter `~/.hermes/tools`), das Profil `markus-welt` und Port 8765. Abweichende
Pfade kommen in `pult.conf` (Vorlage: `pult.conf.beispiel`). Beim Start zeigt es die Adressen mit Schlüssel an.

## Zugang

- Beim ersten Start entsteht ein Schlüssel in `~/.config/hermes-pult/schluessel` (nur für dich lesbar).
- Der erste Aufruf mit `?k=<Schlüssel>` setzt ein Cookie; danach braucht die Adresse keinen Schlüssel mehr. Alternativ
  fragt die Seite nach dem Schlüssel.
- Ohne Schlüssel liefert der Server keine Daten. Das Protokoll enthält weder Inhalte noch den Schlüssel.
- Neuer Schlüssel: Datei löschen und neu starten; alle Geräte melden sich dann neu an.

## Mac und iPhone

- **Mac:** `http://localhost:8765/?k=…` in Safari öffnen, dann *Ablage → Zum Dock hinzufügen*.
- **iPhone im selben WLAN:** `http://<Mac-Name>.local:8765/?k=…` in Safari öffnen, dann *Teilen → Zum Home-Bildschirm*.
  Die Home-Bildschirm-App bekommt den Schlüssel über das Manifest mit, weil sie eigene Cookies hat.
- Die Verbindung im WLAN ist unverschlüsselt (http). Nur im eigenen Netz verwenden. Unterwegs: Tailscale auf Mac und
  iPhone, dann über die Tailscale-Adresse des Macs.
- Nur auf dem Mac: `PULT_ADRESSE=127.0.0.1` in `pult.conf`.

## Tests

```sh
~/.hermes/hermes-agent/.venv/bin/python tests/test_pult.py
```

Sie laufen gegen einen leeren Vault im Temp-Ordner und schicken nichts an ein Modell.
