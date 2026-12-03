"use strict";

const $ = (id) => document.getElementById(id);
const ansichten = ["anmelden", "pult", "lauf", "hilfe"];
let ablaeufe = [];
let laufStand = -1;
let frageId = null;
let abfrage = null;
let gezeigteMeldungen = 0;

function zeigeAnsicht(name) {
  for (const a of ansichten) $(a).hidden = a !== name;
  $("reiter-pult").setAttribute("aria-current", name === "hilfe" ? "false" : "page");
  $("reiter-hilfe").setAttribute("aria-current", name === "hilfe" ? "page" : "false");
}

async function api(pfad, daten) {
  const optionen = daten === undefined
    ? { credentials: "same-origin" }
    : { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Pult": "1" }, body: JSON.stringify(daten) };
  const antwort = await fetch(pfad, optionen);
  if (antwort.status === 401) {
    zeigeAnsicht("anmelden");
    throw new Error("anmelden");
  }
  const inhalt = await antwort.json().catch(() => ({}));
  if (!antwort.ok) throw new Error(inhalt.fehler || "Das hat nicht geklappt.");
  return inhalt;
}

function element(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined) el.textContent = text;
  return el;
}

// --- Übersicht ---

async function ladePult() {
  zeigeAnsicht("pult");
  const [{ ablaeufe: liste }, { punkte }] = await Promise.all([api("/api/ablaeufe"), api("/api/uebersicht")]);
  ablaeufe = liste;
  const titel = Object.fromEntries(liste.map((a) => [a.name, a.titel]));

  const wartet = $("wartet");
  wartet.replaceChildren();
  for (const p of punkte) {
    const li = element("li");
    const knopf = element("button");
    knopf.type = "button";
    const links = element("span");
    links.append(element("span", "titel", titel[p.ablauf] || p.ablauf), element("br"), element("span", "zusatz", p.text));
    knopf.append(links, element("span", "pfeil", "›"));
    knopf.setAttribute("aria-label", `${titel[p.ablauf] || p.ablauf}: ${p.text}`);
    knopf.addEventListener("click", () => starte(p.ablauf));
    li.append(knopf);
    wartet.append(li);
  }
  $("wartet-leer").hidden = punkte.length > 0;

  const gruppen = $("gruppen");
  gruppen.replaceChildren();
  const nachGruppe = new Map();
  for (const a of liste) {
    if (!nachGruppe.has(a.gruppe)) nachGruppe.set(a.gruppe, []);
    nachGruppe.get(a.gruppe).push(a);
  }
  let nummer = 0;
  for (const [gruppe, eintraege] of nachGruppe) {
    const block = element("section", "gruppe");
    const id = `gruppe-${nummer++}`;
    block.setAttribute("aria-labelledby", id);
    const kopf = element("h2", "", gruppe);
    kopf.id = id;
    const ul = element("ul", "ablaeufe");
    for (const a of eintraege) {
      const li = element("li");
      const knopf = element("button");
      knopf.type = "button";
      knopf.append(element("span", "titel", a.titel), element("span", "text", a.text));
      knopf.addEventListener("click", () => starte(a.name));
      li.append(knopf);
      ul.append(li);
    }
    block.append(kopf, ul);
    gruppen.append(block);
  }

  // Läuft noch etwas (etwa auf dem anderen Gerät begonnen)? Dann dort weitermachen.
  const { lauf } = await api("/api/lauf");
  if (lauf && !lauf.fertig) zeigeLauf(lauf);
}

// --- Ablauf ---

async function starte(name) {
  try {
    const { lauf } = await api("/api/start", { ablauf: name });
    laufStand = -1;
    gezeigteMeldungen = 0;
    $("verlauf").replaceChildren();
    zeigeLauf(lauf);
  } catch (fehler) {
    if (fehler.message !== "anmelden") alert(fehler.message);
  }
}

function zeigeLauf(lauf) {
  if ($("lauf").hidden) {
    zeigeAnsicht("lauf");
    laufStand = -1;
    gezeigteMeldungen = 0;
    $("verlauf").replaceChildren();
  }
  rendereLauf(lauf);
  plane();
}

function plane() {
  clearTimeout(abfrage);
  abfrage = setTimeout(async () => {
    try {
      const { lauf } = await api("/api/lauf");
      if (lauf) rendereLauf(lauf);
      if (lauf && !lauf.fertig && !$("lauf").hidden) plane();
    } catch (fehler) {
      if (fehler.message !== "anmelden") plane();
    }
  }, document.hidden ? 4000 : 700);
}

function rendereLauf(lauf) {
  if (lauf.stand === laufStand) return;
  laufStand = lauf.stand;
  $("lauf-titel").textContent = lauf.titel;

  const verlauf = $("verlauf");
  for (const m of lauf.meldungen.slice(gezeigteMeldungen)) {
    const klasse = m.art === "antwort" ? "antwort" : m.art === "frage" ? "frage-alt" : "meldung";
    verlauf.append(element("li", klasse, m.text));
  }
  gezeigteMeldungen = lauf.meldungen.length;

  const frage = lauf.frage;
  $("frage").hidden = !frage;
  $("abbrechen").hidden = lauf.fertig;
  if (frage && frage.id !== frageId) {
    frageId = frage.id;
    $("frage-text").textContent = frage.text;
    const wahl = $("wahl");
    wahl.replaceChildren();
    for (const w of frage.wahl || []) {
      const knopf = element("button", "", w);
      knopf.type = "button";
      knopf.addEventListener("click", () => antworte(w));
      wahl.append(knopf);
    }
    wahl.hidden = !frage.wahl;
    // Bei Auswahlfragen liegen eigene Worte hinter einem Knopf, sonst ist das Textfeld gleich offen.
    $("eigene").hidden = !frage.wahl;
    $("eigene").setAttribute("aria-expanded", "false");
    $("frei").hidden = Boolean(frage.wahl);
    $("frei-label").textContent = frage.wahl ? "In eigenen Worten" : "Deine Antwort";
    $("frei-text").value = "";
    $("frei-ueberspringen").hidden = Boolean(frage.wahl);
    $("frage-text").focus();
    $("frage").scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  if (!frage) frageId = null;

  $("ende").hidden = !lauf.fertig;
  if (lauf.fertig) {
    $("ende-text").textContent = lauf.fehler || lauf.ergebnis || "Fertig.";
    $("zurueck").focus();
  }
}

async function antworte(text) {
  if (!frageId) return;
  const knoepfe = document.querySelectorAll("#frage button");
  knoepfe.forEach((k) => (k.disabled = true));
  try {
    await api("/api/antwort", { frage: frageId, antwort: text });
    plane();
  } catch (fehler) {
    if (fehler.message !== "anmelden") alert(fehler.message);
  } finally {
    knoepfe.forEach((k) => (k.disabled = false));
  }
}

// --- Hilfe ---

function zeigeHilfe() {
  zeigeAnsicht("hilfe");
  const liste = $("hilfe-liste");
  liste.replaceChildren();
  for (const a of ablaeufe) {
    const eintrag = element("div", "hilfe-eintrag");
    eintrag.append(element("h3", "", `${a.titel} · ${a.gruppe}`), element("p", "", a.text));
    liste.append(eintrag);
  }
  $("inhalt").focus();
}

// --- Ereignisse ---

document.addEventListener("DOMContentLoaded", () => {
  $("heim").addEventListener("click", () => ladePult().catch(() => {}));
  $("reiter-pult").addEventListener("click", () => ladePult().catch(() => {}));
  $("reiter-hilfe").addEventListener("click", zeigeHilfe);
  $("zurueck").addEventListener("click", () => ladePult().catch(() => {}));
  $("abbrechen").addEventListener("click", async () => {
    await api("/api/abbrechen", {}).catch(() => {});
    plane();
  });
  $("frei").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("frei-text").value.trim();
    if (text) antworte(text);
  });
  $("frei-ueberspringen").addEventListener("click", () => antworte(""));
  $("eigene").addEventListener("click", () => {
    $("frei").hidden = false;
    $("eigene").hidden = true;
    $("eigene").setAttribute("aria-expanded", "true");
    $("frei-text").focus();
  });
  $("anmelden-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("anmelden-fehler").textContent = "";
    try {
      await api("/api/anmelden", { schluessel: $("schluessel").value.trim() });
      $("schluessel").value = "";
      ladePult().catch(() => {});
    } catch (fehler) {
      $("anmelden-fehler").textContent = fehler.message === "anmelden" ? "Falscher Schlüssel." : fehler.message;
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !$("lauf").hidden) plane();
  });
  ladePult().catch(() => {});
});
