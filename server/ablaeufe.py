"""Die Bedienabläufe des Plugins markus-affekt, wie sie das Pult anbietet.

Jeder Ablauf ist derselbe Code wie der Slash-Befehl im Terminal; das Pult reicht nur einen anderen Dialog
hinein (Fragen und Anzeigen über den Browser statt über Hermes' Auswahlfeld). Hier steht nichts Persönliches:
Inhalte kommen zur Laufzeit aus dem Vault auf dem Mac.
"""
import importlib
import os
import sys
from pathlib import Path

PLUGINS = Path(os.environ.get("PULT_PLUGINS", "~/.hermes/profiles/markus-welt/plugins")).expanduser()
PAKET = os.environ.get("PULT_PAKET", "markus-affekt")
SITZUNG = "hermes-pult"  # eigene Sitzungskennung: Was hier „vertieft“ würde, gehört ins Gespräch


def modul(name: str):
    if str(PLUGINS) not in sys.path:
        sys.path.insert(0, str(PLUGINS))
    return importlib.import_module(f"{PAKET}.{name}")


def llm_fn():
    """Modellzugang über Hermes, mit derselben Freigabe-Prüfung und demselben Protokoll wie im Chat.
    Ohne laufende Hermes-Umgebung None: Dann bieten die Abläufe an, selbst zu formulieren."""
    try:
        from agent.plugin_llm import PluginLlm
    except Exception:
        return None
    zugang = PluginLlm(plugin_id=PAKET)

    def frag(prompt):
        ergebnis = zugang.complete([{"role": "user", "content": prompt}], max_tokens=400, timeout=30.0,
                                   purpose=f"{PAKET}: Bedienablauf im Pult")
        return getattr(ergebnis, "text", "")
    return frag


def speicher():
    """Hermes' Gedächtnis (USER.md, MEMORY.md) von der Platte. Ein laufender Chat sieht Änderungen erst
    beim nächsten Start."""
    try:
        from tools.memory_tool import load_on_disk_store
        return load_on_disk_store()
    except Exception:
        return None


# Name → (Titel, Gruppe, Beschreibung, Funktion(dialog) → Text)
def _lernen(d):
    return modul("bedienung").lernen_durchgehen(d, memory_store=speicher())


def _lernen_liste(_d):
    return modul("lernen").befehl_lernen("", memory_store=speicher())


def _frage(d):
    return modul("neugier").befehl(d, "", llm_fn=llm_fn(), sitzung=SITZUNG)[0]


def _frage_bericht(d):
    return modul("neugier").befehl(d, "bericht")[0]


ABLAEUFE = {
    "lernen": ("Lernen", "Täglich", "Offene Einträge einzeln: Stimmt, Ändern, Verwerfen oder Später; "
               "danach, ob ChatGPT sie verwenden darf.", _lernen),
    "lernen-liste": ("Lernen: Liste", "Täglich", "Alle offenen Einträge mit Nummern.", _lernen_liste),
    "buch": ("Buch des Tages", "Täglich", "Ein Buch aus dem Regal: Fotos oder Textdateien von 1 bis 10 Seiten "
             "einlesen, lokal speichern, dann über die Freigabe entscheiden.",
             lambda d: modul("buch").buch_dialog(d)),
    "buch-pruefen": ("Seiten prüfen", "Täglich", "Gespeicherte Seiten mit dem Foto vergleichen; erst dann gelten "
                     "sie als geprüft.", lambda d: modul("buch").pruefen_dialog(d)),
    "frage": ("Frage des Tages", "Täglich", "Hermes fragt dich, woran er weiterdenkt. Lokal beantworten, später "
              "oder nicht mehr dazu. Vertiefen mit ChatGPT geht im Chat.", _frage),
    "deutung": ("Deutung", "Lesen und Deuten", "Die letzte Antwort von Hermes als Deutung: Trifft meine Sicht, "
                "Präzisieren, Widersprechen oder Verwerfen, in deinen Worten.",
                lambda d: modul("deutung").befehl(d, "")),
    "deutung-liste": ("Deutungen: Verlauf", "Lesen und Deuten", "Alle festgehaltenen Deutungen.",
                      lambda d: modul("deutung").befehl(d, "liste")),
    "haltung": ("Lesehaltungen", "Lesen und Deuten", "Aus Deutungen, bei denen sich etwas bewegt hat, einen Satz "
                "für andere Werke machen: bestätigen, ändern, verwerfen, freigeben.",
                lambda d: modul("haltung").befehl(d, "", llm_fn=llm_fn())),
    "haltung-liste": ("Lesehaltungen: Liste", "Lesen und Deuten", "Die aktiven Lesehaltungen mit Nummern.",
                      lambda d: modul("haltung").befehl(d, "liste")),
    "haltung-neu": ("Lesehaltung festhalten", "Lesen und Deuten", "Selbst eine Haltung formulieren, ohne Deutung.",
                    lambda d: modul("haltung").befehl(d, "neu")),
    "lesen": ("Lesenotizen", "Lesen und Deuten", "Was Hermes weitergedacht hat: Weiterdenken, So habe ich es "
              "erlebt, Passt nicht oder Später.", lambda d: modul("bedienung").lesen(d)),
    "bibliothek": ("Bibliothek", "Bibliothek", "Drei Bücher aus dem Regal: Lesestand, dann warum es bei dir steht, "
                   "in deinen Worten.", lambda d: modul("bibliothek").befehl(d, "")),
    "bibliothek-regal": ("Regal-Liste", "Bibliothek", "Die Liste aus den Buchkarten neu schreiben, ansehen und "
                         "über die Freigabe entscheiden.", lambda d: modul("bibliothek").befehl(d, "regal")),
    "quelle": ("Quelle", "Prüfen", "Worauf sich die letzte Antwort gestützt hat; dort korrigieren.",
               lambda d: modul("bedienung").quelle(d)),
    "frage-bericht": ("Fragen: Rückblick", "Prüfen", "Die Fragen der letzten sieben Tage und deine Reaktionen.",
                      _frage_bericht),
    "einfuehrung": ("Einführung", "Hilfe", "Geführte Einführung in fünf Schritten.",
                    lambda d: modul("bedienung").einfuehrung(d, memory_store=speicher())),
}

# Antworten, die im Pult nicht tragen: Sie bereiten etwas für das laufende Gespräch vor.
NUR_IM_CHAT = {"Mit ChatGPT vertiefen"}


def uebersicht() -> list:
    """Was wartet, ohne Nebenwirkung (anders als die Startzeile im Terminal, die Tageshinweise verbraucht)."""
    punkte = []

    def versuch(name, fn):
        try:
            text = fn()
        except Exception:
            text = ""
        if text:
            punkte.append({"ablauf": name, "text": text})

    def lernen_text():
        n = len(modul("lernen").eintraege())
        return f"{n} {'Eintrag wartet' if n == 1 else 'Einträge warten'}" if n else ""

    def lesen_text():
        n = len(modul("bedienung").lesenotizen())
        return f"{n} neue Lesenotiz{'en' if n > 1 else ''}" if n else ""

    def buch_text():
        buch = modul("buch")
        if not buch.heute_offen():
            return ""
        b = buch.vorschlag()
        return f"{b['titel']}" + (f" ({b['autor']})" if b.get("autor") else "") if b else ""

    def bibliothek_text():
        bib = modul("bibliothek")
        n = len(bib.offene()) + len(bib.nachzufragen())
        return f"{n} Bücher warten auf deine Worte" if n else ""

    def haltung_text():
        n = len(modul("haltung").quellen())
        return f"{n} Deutung{'en' if n > 1 else ''} für eine Lesehaltung" if n else ""

    def frage_text():
        return "Hermes hätte eine Frage" if modul("neugier").hat_material() else ""

    versuch("lernen", lernen_text)
    versuch("buch", buch_text)
    versuch("haltung", haltung_text)
    versuch("lesen", lesen_text)
    versuch("bibliothek", bibliothek_text)
    versuch("frage", frage_text)
    return punkte
