# IMPLEMENTATION_PLAN.md – Schrittweiser Umsetzungsplan

Dieser Plan setzt die in [SPEC.md](file:///e:/code/color/SPEC.md) definierte Architektur in fünf klar abgegrenzten Phasen um. Jede Phase endet mit einem konkreten Verifikationsschritt.

---

## Phase 1 – Projekt-Setup, Repo-Hygiene & GitHub-Pages-CI/CD

### Ziel
Ein lauffähiges, leeres PWA-Grundgerüst mit sauberem Git-Schutz für lokale PDFs/Rohdaten und automatischem Deployment auf GitHub Pages (inkl. iOS Home-Screen-Test).

### Aufgaben & Deliverables
1. **`.gitignore` einrichten:**
   * Ausschließen von `node_modules/`, `dist/`, `raw/`, `*.pdf`, `*review*.html`, `__pycache__/`, `.venv/`.
   * Hinweis: Bestehende Referenzdateien im Root (`*.pdf`, `*.png`) werden entweder nach `raw/` verschoben (sobald lokal benötigt) oder explizit nicht eingecheckt.
2. **Frontend-Projekt initialisieren:**
   * `package.json`, `tsconfig.json`, `vite.config.ts`, Tailwind CSS Setup.
   * `vite-plugin-pwa` mit `registerType: 'prompt'` und `workbox.globPatterns` für alle Assets inkl. `data/**/*.json` (Full Precache).
   * `base`-Pfad in `vite.config.ts` sauber über Umgebungsvariable oder Repo-Namen konfigurieren.
3. **iOS PWA Shell & Icons:**
   * `public/icons/`: App-Icons (`192x192.png`, `512x512.png`, `apple-touch-icon.png` 180×180).
   * `index.html`: `viewport-fit=cover`, `apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style`, Link auf `apple-touch-icon`.
   * Minimaler App-Platzhalter mit Update-Banner-Hook (`useRegisterSW`).
4. **GitHub Actions Workflow:**
   * `.github/workflows/deploy.yml`: `npm ci` → `npm test` → `npm run build` → Deploy auf GitHub Pages via `actions/deploy-pages`.

### Abnahmekriterien (Definition of Done)
* `npm run build` läuft fehlerfrei durch und erzeugt den Service Worker inkl. Precache-Manifest.
* Deployment über GitHub Actions auf GitHub Pages funktioniert.
* Auf dem iPhone lässt sich die Seite über Safari → „Zum Home-Bildschirm“ installieren und öffnet im Standalone-Modus (ohne Browser-Adressleiste).

---

## Phase 2 – Lokale Python-Pipeline: Stift-Daten (`pens/*.json`)

### Ziel
Die drei vorhandenen Stift-Sets (`Infiart 240`, `Languo 90`, `Ohuhu 120`) automatisiert in saubere, kalibrierte JSON-Dateien umwandeln und visuell gegen die Quellbilder verifizieren.

### Aufgaben & Deliverables
1. **Python-Basis (`scripts/requirements.txt` & `scripts/color_utils.py`):**
   * Abhängigkeiten: `pymupdf`, `pillow`, `numpy` (ggf. `scipy` oder reines `numpy` für sRGB→XYZ→CIELAB D65).
   * Hilfsfunktionen: sRGB → Hex, sRGB → CIELAB (`[L*, a*, b*]`), Weißpunkt-Skalierung (Papier-Weißabgleich), Median-RGB aus Maske mit Ausreißer-Trimming.
2. **Extraktor `scripts/extract_pens_infiart.py` (`Infiart_240.png` → `public/data/pens/infiart-240.json`):**
   * 15×16-Kreisraster lokalisieren, inneren Bereich mit Text aussparen und äußeren Farbring samplen.
   * Codes in Rasterreihenfolge hinterlegen/extrahieren; Sonderfarben automatisch taggen (`M 01–M 12` → `["metallic"]`, `F`/`FP` → `["neon"]` bzw. `["pastel"]` je nach gewünschter Filtergruppe).
3. **Extraktor `scripts/extract_pens_languo.py` (`Languo_90.png` → `public/data/pens/languo-90.json`):**
   * Rechteck-Raster (inkl. kürzerer letzter Zeile mit 6 Feldern) erkennen, obere/untere Randstreifen außerhalb des weißen/grauen Textes samplen.
   * Codes (`BG-902` etc.) sauber zuordnen.
4. **Extraktor `scripts/extract_pens_ohuhu.py` (`Ohuhu_120.png` → `public/data/pens/ohuhu-120.json`):**
   * 10×12-Kreisraster erkennen, für jeden Kreis ausschließlich eine Maske innerhalb der **oberen rechten Diagonale** (oberhalb der Trennlinie, mit Sicherheitsabstand zum schwarzen Rand) samplen.
   * **Papier-Weißabgleich:** Referenzweiß aus dem leeren Hintergrund zwischen den Kreisen messen und die gesampelten RGB-Werte vor der `lab`-Berechnung entsprechend normalisieren.
   * Sonderfall dunkle Vollflächen (`CG121`, `120`) ohne weiße obere Hälfte korrekt behandeln.
5. **HTML-Review-Generator:**
   * Jedes Stift-Skript erzeugt lokal eine temporäre `review_<set>.html`, die Original-Crop und extrahierte Hex-Farbe + Code nebeneinander darstellt.
6. **`public/data/manifest.json` (Teil 1):**
   * Alle drei Stift-Sets registrieren.

### Abnahmekriterien (Definition of Done)
* `infiart-240.json` (240 Einträge), `languo-90.json` (90 Einträge) und `ohuhu-120.json` (120 Einträge) sind valide erzeugt.
* Stichprobe im `review_<set>.html` zeigt für alle Sets (inkl. Ohuhu-Weißabgleich und Infiart-Metallic/Neon-Tags) stimmige Farben und korrekte Codes.

---

## Phase 3 – Lokale Python-Pipeline: Hachette-Bücher (`books/*.json`) & Review-Tool

### Ziel
Aus *Hachette Coloriages Mystères*-PDFs die Farbpaletten aller Motivseiten zuverlässig extrahieren, fehlende/übersprungene Buchstaben korrekt erkennen und per lokalem HTML-Review-Tool auf 100 % Qualität bringen.

### Aufgaben & Deliverables
1. **Extraktor `scripts/extract_book.py`:**
   * Parameter pro Buch: `pdf_path`, `book_id`, `title`, `start_page` (z. B. 4), `end_page` (z. B. 103 – schließt Lösungsseiten aus), `first_motif_number` (1).
   * **Legendenerkennung pro Seite:**
     * Unteren Seitenbereich (~unterste 12 %) mit `PyMuPDF` in ausreichender DPI rendern.
     * Farbige Quadrate der Legenden-Reihe automatisch per Kontur-/Projektionsanalyse segmentieren (tolerant gegenüber leichtem Scan-Versatz).
     * **Farbsampling:** Inneres ~40 %-Zentrum (wo der weiße/schwarze Buchstabe sitzt) sowie äußeren ~15 %-Rand aussparen; aus dem verbleibenden Innenring den Median-RGB-Wert und daraus Hex + CIELAB berechnen.
   * **Label-Erkennung (ohne schweres OCR-Bundle im Browser):**
     * Leichtgewichtiges Template-Matching (auf Basis der einheitlichen Hachette-Schriftart, z. B. normalisierte 24×24-Bitmaps der Zeichen `0–9, a–z` aus dem ersten Buch extrahiert) zur Erkennung der echten Zeichen inkl. Lücken (`l`, `o`, `i`, `g`, `c`, `d` …).
     * Konfidenz-Score pro Zeichen berechnen, um unsichere Erkennungen im Review-Tool hervorzuheben.
2. **Lokales HTML-Review- & Korrektur-Tool (`review_<book>.html`):**
   * Zeigt pro Motiv: Motiv-Nr., Original-Ausschnitt der unteren Legenden-Leiste (nur lokal im Review!), direkt darunter die erkannten Farbfelder mit editierbaren Label-Inputs.
   * Markiert automatisch Auffälligkeiten (z. B. unerwartete Lücken in der Zeichenfolge, niedrige Erkennungs-Konfidenz, verdächtig helle/dunkle Farbsprünge).
   * Button „Korrigiertes JSON exportieren“ → speichert die bereinigte `public/data/books/<book-id>.json`.
3. **Erstes Buch aufbereiten & in `manifest.json` eintragen:**
   * `public/data/books/disney-princesses.json` (100 Motive) generieren und verifizieren.

### Abnahmekriterien (Definition of Done)
* Alle 100 Motive aus dem Referenz-PDF sind in `disney-princesses.json` extrahiert (Lösungsseiten 104–128 nicht enthalten).
* Bekannte Lücken-Motive (z. B. Motiv 3, 27, 83, 100) haben exakt die im PDF abgedruckten Labels und saubere Median-Hex-Werte ohne Text-Verfälschung.

---

## Phase 4 – Matching-Engine (CIEDE2000) & IndexedDB-Layer

### Ziel
Die komplette Fachlogik (Farbabstand, Stift-Matching, Duplikat-Erkennung, Alternativen, Persistenz) unabhängig von der UI bauen und per Unit-Tests absichern.

### Aufgaben & Deliverables
1. **Typen (`src/lib/types.ts`):**
   * TypeScript-Interfaces für `Manifest`, `PenSet`, `Pen`, `Book`, `Motif`, `Swatch`, `UserSettings`, `MotifProgress`, `MatchResult`.
2. **CIEDE2000-Implementierung (`src/lib/ciede2000.ts`):**
   * Exakte Implementierung der CIEDE2000-Formel ($k_L = k_C = k_H = 1$) auf Basis der vorberechneten `[L*, a*, b*]`-Tupel.
   * Qualitäts-Klassifizierung (`excellent`, `good`, `fair`, `poor`) inkl. deutscher Kurzlabels.
3. **Matching-Engine (`src/lib/matcher.ts`):**
   * Filterung des Stift-Pools nach `activeSetIds`, `disabledPens` und `excludedTags`.
   * Berechnung des Best-Match pro Swatch (oder Berücksichtigung eines gespeicherten `overrides[label]`).
   * Berechnung der Top-$N$ Alternativen (z. B. 8) pro Swatch.
   * **Duplikat-Zählung:** Ermitteln, wie oft jeder `pen.id` im aktuellen Motiv verwendet wird (`usageCount > 1` → Duplikat-Warn-Flag).
   * Gruppierungs-Helfer für die „Stifte raussuchen“-Ansicht (gruppiert nach `penSet.name` und sortiert nach `pen.code`).
4. **IndexedDB-Wrapper (`src/lib/db.ts`):**
   * Datenbank `color-matcher-db` (Version 1) mit Object-Stores `kv` und `motifProgress`.
   * Typsichere Async-Methoden: `getSettings()`, `saveSettings()`, `getDisabledPens()`, `toggleDisabledPen()`, `getMotifProgress()`, `getAllBookProgress()`, `toggleCheckedLabel()`, `setMotifOverride()`, `clearMotifOverride()`.
5. **Unit-Tests (Vitest):**
   * Referenz-Testvektoren nach Sharma, Wu, Dalal (2005) für CIEDE2000 ($\Delta E_{00}$-Genauigkeit `< 0.0001`).
   * Tests für Duplikat-Erkennung, Override-Vorrang, Tag-Filterung und Leer-Markierung.

### Abnahmekriterien (Definition of Done)
* Alle Vitest-Tests (insbesondere die Sharma-2005-Referenzpaare für CIEDE2000) laufen grün.
* `matcher.ts` verarbeitet ein 27-Farben-Motiv gegen 450 Stifte in unter 10 ms.

---

## Phase 5 – Mobile-First iPhone-PWA-UI & Offline-Verifikation

### Ziel
Eine auf Einhand-Bedienung am iPhone optimierte Oberfläche, die beim echten Ausmalen schnell, ruhig und fehlerresistent funktioniert.

### Aufgaben & Deliverables
1. **Daten-Loader & Update-Handling (`src/lib/dataLoader.ts` + Banner):**
   * Lädt `manifest.json` sowie benötigte `pens/*.json` und `books/*.json` über `import.meta.env.BASE_URL`.
   * Service-Worker-Update-Banner bei neuen Buch-/Stift-Releases.
2. **Buch- & Motiv-Auswahl (Start-Screen):**
   * Buch-Dropdown/Liste (falls mehrere Bücher vorhanden).
   * Kompakte Motiv-Auswahl: direktes Nummern-Eingabefeld/Grid (`1–100`) mit Status-Indikatoren pro Motiv (`Offen`, `In Arbeit X/Y`, `Fertig` mit Häkchen) + Filter („Alle“ / „In Arbeit“ / „Fertig“).
3. **Motiv-Ausmal-Screen (Kernansicht):**
   * **Header:** Buchtitel, „Motiv #N“, Fortschrittszähler (`X / Y fertig`), optionales Screen-Wake-Lock-Toggle.
   * **Segment-Umschalter:** `Legende (1..z)` ↔ `Stifte raussuchen`.
   * **Legenden-Ansicht:**
     * Eine Zeile/Karte pro Swatch: Label-Badge (in Originalfarbe mit kontrastierender Schrift), direkt daneben **Split-Farbvorschau** (links Zielfarbe, rechts Stiftfarbe), Set-Name + Stift-Code (groß & lesbar), $\Delta E_{00}$-Qualitätsindikator, ggf. **Duplikat-Warn-Badge** („2× verwendet“) oder **Manuell-Badge**.
     * Große Checkbox/Tap-Fläche (`>= 44×44 px`) zum Abhaken als „fertig ausgemalt“ (abgehakte Zeilen werden dezent gedimmt/nach unten optional einklappbar).
   * **Stifte-raussuchen-Ansicht:**
     * Gruppiert nach Stift-Set (z. B. *Infiart 240*, *Ohuhu 120*) und sortiert nach Code – ideal, um vor dem Malen alle benötigten Stifte aus den Mäppchen zu ziehen. Zeigt pro Stift die zugehörigen Legenden-Labels (`für 3, 7`).
4. **Split-Farbvergleichs-Modal (Manuelle Korrektur):**
   * Öffnet beim Antippen einer Farbzeile.
   * Großer direkter 50/50-Farbvergleich ohne Rand dazwischen (Zielfarbe vs. gewählter/vorgeschlagener Stift).
   * Liste der Top-8-Alternativen aus allen aktiven, nicht-leeren Stiften mit jeweiligem Split-Swatch, Code, Set-Name und $\Delta E_{00}$.
   * Button „Auf Best-Match zurücksetzen“ (falls Override aktiv) und Schnellaktion „Stift als leer markieren“ (aktualisiert das Motiv sofort neu).
5. **Stift-Set-Verwaltung (Drawer / Tab „Meine Stifte“):**
   * Checkboxen für aktive Stift-Sets (`Infiart 240`, `Languo 90`, `Ohuhu 120`).
   * Toggles für Sonderfarben-Filter (z. B. „Metallic ausschließen“, „Neon ausschließen“).
   * Durchsuchbare Liste aller Stifte eines Sets, um einzelne Stifte als „leer / deaktiviert“ ein- oder auszuschalten.

### Abnahmekriterien (Definition of Done)
* Vollständiger Durchlauf auf einem echten iPhone (Safari → „Zum Home-Bildschirm“):
  * App startet im **Flugmodus** komplett offline, lädt alle Bücher & Stift-Sets.
  * Motiv wählen → Stifte raussuchen → in Legenden-Ansicht wechseln → 3 Farben abhaken → 1 Farbe manuell korrigieren → 1 Stift als leer markieren → App komplett schließen & neu öffnen → gesamter Zustand ist aus IndexedDB wiederhergestellt.
  * Kein horizontales Scrollen, Safe-Areas oben/unten sauber berücksichtigt.
