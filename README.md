# Ausmalbuch-Stift-Matcher

Eine mobile Progressive Web App (PWA) zum Zuordnen von Motivfarben aus
**Hachette Coloriages Mystères** zu echten Stiften aus verschiedenen
Stift-Sets. Die App läuft als eigenständige Web-App auf dem iPhone und kann
für die Offline-Nutzung als Startbildschirm-App installiert werden.

> **Hinweis zu KI:** Dieses Projekt wurde mit Hilfe generativer KI
> (generative Artificial Intelligence) entwickelt und ist daher
> **generative-AI-generiert**. Die Datenextraktion, die Implementierung und
> diese Dokumentation wurden durch KI-gestützte Werkzeuge unterstützt.

## Funktionen

- Auswählen verschiedener Ausmalbücher und Motive
- CIELAB-Farbvergleich mit der CIEDE2000-Formel (Delta E 2000)
- Automatische Zuordnung zu aktiven Stift-Sets
- Anzeige der besten Treffer, Alternativen und Farbqualität
- Manuelle Auswahl und Speicherung einer besseren Stift-Alternative
- Gruppierte „Stifte raussuchen“-Ansicht für ein Motiv
- Aktivieren oder Deaktivieren einzelner Stift-Sets und Stifte
- Hervorhebung mehrfach verwendeter Stifte innerhalb eines Motivs
- Lokales Speichern von Fortschritt, Overrides und Stift-Einstellungen
- Vollständiges Offline-Caching über einen Service Worker
- Installation als PWA über den iPhone-Safari-Befehl
  „Zum Home-Bildschirm“

## Enthaltene Daten

Derzeit sind folgende Daten im öffentlichen Projekt enthalten:

| Kategorie | Inhalte |
| --- | --- |
| Bücher | Disney Princesses; Disney Princesses – Tome 2; Petites Poupées |
| Stift-Sets | Infiart 240; Languo 90; Ohuhu 120; Funnastic 24; Guangna 288 |

Die Daten liegen ausschließlich als kleine JSON-Dateien in `public/data/`.
PDFs, Buchscans und andere geschützte Quelldateien werden nicht mit dem
Repository ausgeliefert.

## Technischer Aufbau

- React 19
- TypeScript
- Vite 6
- Tailwind CSS 4
- `vite-plugin-pwa` und Workbox
- IndexedDB für lokalen Benutzerzustand
- CIEDE2000/CIELAB-Matching
- Python 3 mit Pillow, NumPy und PyMuPDF für die lokale Datenaufbereitung

Der Berechnungsablauf ist:

```text
Lokale Quelldatei -> Python-Extraktion -> JSON-Farbdaten
                                     -> React/Vite-PWA
                                     -> IndexedDB für Fortschritt
```

Die PWA speichert keine persönlichen Informationen auf einem Server. Buch-
und Stift-Einstellungen sowie Motivfortschritte bleiben lokal im Browser.

## Voraussetzungen

Für die App-Entwicklung werden benötigt:

- Node.js 22 oder neuer
- npm

Für die optionalen Python-Datenextraktionsskripte werden zusätzlich
Python 3 und die Abhängigkeiten aus `scripts/requirements.txt` benötigt.

## Lokale Entwicklung

```bash
npm ci
npm run dev
```

Die Entwicklungsadresse zeigt Vite üblicherweise auf
`http://localhost:5173`.

Weitere Befehle:

```bash
npm run typecheck  # TypeScript-Prüfung
npm test           # Unit-Tests
npm run build      # Produktionsbuild
npm run preview    # Produktionsbuild lokal testen
```

## Produktion und Deployment

Das Projekt wird über die GitHub-Actions-Workflowdatei
`.github/workflows/deploy.yml` auf GitHub Pages gebaut und veröffentlicht.
Der Workflow führt Typecheck und Tests aus und erstellt danach den PWA-Build.

Für einen Build mit einem Repository-Unterpfad:

```bash
BASE_PATH=/PPP/ npm run build
```

`BASE_PATH` wird in `vite.config.ts` für Vite-Basispfad, PWA-Manifest und
Service-Worker-Scope verwendet.

## Daten extrahieren

Die Quelldateien für die Extraktion liegen absichtlich außerhalb des
Repositorys oder werden über `.gitignore` ausgeschlossen.

Python-Abhängigkeiten installieren:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
```

Die Stift-Charts werden mit ihren jeweiligen Skripten erzeugt, sofern die
passende Bilddatei im Projektstamm vorhanden ist:

```bash
python scripts/extract_pens_infiart.py
python scripts/extract_pens_languo.py
python scripts/extract_pens_ohuhu.py
python scripts/extract_pens_funnastic.py
python scripts/extract_pens_guangna.py
```

Die Skripte schreiben die zugehörigen JSON-Dateien nach
`public/data/pens/` und erzeugen lokale Review-Dateien für die Kontrolle.

Ein Hachette-Buch kann mit `extract_book.py` verarbeitet werden:

```bash
python scripts/extract_book.py \
  --pdf raw/buch.pdf \
  --book-id buch-id \
  --title "Buchtitel" \
  --start-page 4 \
  --end-page 103
```

Die Ausgabedatei liegt standardmäßig unter
`public/data/books/<book-id>.json`. Die genaue Anzahl und Zuordnung der
PDF-Seiten muss pro Buch angepasst werden.

## Projektstruktur

```text
.github/workflows/    GitHub-Actions-Deployment
public/data/          Bücher, Stift-Sets und Manifest
public/icons/         PWA- und iOS-App-Symbole
scripts/              Lokale Python-Pipeline zur Datenextraktion
src/components/       React-Oberflächen
src/lib/              Datenladen, Matching, CIEDE2000 und IndexedDB
src/App.tsx           Zustände und App-Navigation
vite.config.ts        Vite-, PWA- und Base-Path-Konfiguration
SPEC.md               Technische Produkt- und Architektur-Spezifikation
```

## Datenschutz und Urheberrecht

- Die Anwendung verwendet kein Login und kein Backend.
- Fortschritt und Einstellungen werden ausschließlich lokal in IndexedDB
  gespeichert.
- Roh-PDFs, Ausmalbuch-Scans und Review-Dateien werden nicht eingecheckt.
- Das Repository enthält extrahierte Farbdaten, keine aus den Rohbüchern
  kopierten Seitenbilder oder kompletten PDFs.
- Marken- und Produktnamen gehören ihren jeweiligen Eigentümer:innen.

## Tests

Die Vitest-Suite deckt unter anderem CIEDE2000-Referenzvektoren,
Matching-Duplikate, Overrides, Tag-Filter und IndexedDB-Funktionen ab.

```bash
npm test
npm run typecheck
npm run build
```
