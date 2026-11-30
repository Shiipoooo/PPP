# SPEC.md – Ausmalbuch-Stift-Matcher (PWA)

## 1. Produktüberblick & Leitprinzipien

* **Ziel der App:** Eine mobile Progressive Web App (PWA) primär für das iPhone (iOS Safari → „Zum Home-Bildschirm“), die für jedes Motiv eines *Hachette Coloriages Mystères*-Ausmalbuchs die passenden realen Stifte aus den vorhandenen Stift-Sets der Nutzerin im wahrnehmungsgerechten CIELAB-Farbraum (**CIEDE2000 / Delta E 2000**) zuordnet und den Ausmal-Fortschritt lokal speichert.
* **Zielgruppe:** Genau 1 Person aus der Familie (reines Privatprojekt, kein App Store, keine Monetarisierung, kein Backend, kein Login).
* **Hosting & Repository:** Öffentliches GitHub-Repository mit statischem Frontend-Hosting über **GitHub Pages**.
* **Zentrale Architekturentscheidung (Lokale PC-Pipeline statt In-App-PDF-Parsing):**
  * Gekaufte Ausmalbuch-PDFs und Produkt-/Swatch-Bilder der Stifte werden **einmalig lokal am PC** per Python-Skript ausgewertet und über ein kleines lokales HTML-Review-Tool verifiziert.
  * Ins öffentliche GitHub-Repository gelangen **ausschließlich extrahierte Farb-JSONs** (keine PDFs, keine Scans, keine Bildausschnitte aus den Büchern).
  * **Vorteile:** Urheberrechtlich sauber, Gesamtgröße der Daten < 2 MB, kein `PDF.js` oder Client-seitige OCR (`Tesseract.js`) im Browser, keine iOS-Safari-RAM-/Canvas-Limits und sofortiger Offline-Start.

---

## 2. Systemarchitektur (Überblick)

```text
[Lokal am PC – nicht im Git-Repo]              [Öffentliches GitHub-Repo & Pages]
  • Hachette-PDFs (z. B. 19–100 MB)              • Vite + React + TypeScript PWA
  • Stift-Charts (Infiart/Languo/Ohuhu PNG)      • public/data/manifest.json
           │                                     • public/data/pens/*.json
           ▼                                     • public/data/books/*.json
  Python-Pipeline (PyMuPDF, Pillow, NumPy)                │
  + lokales HTML-Review-Tool  ─── JSON commit ──►  GitHub Actions → GitHub Pages
                                                          │
                                                          ▼
                                               iPhone PWA (100 % Offline)
                                               • Service Worker (Full Precache)
                                               • CIEDE2000-Matching im Browser
                                               • IndexedDB (Fortschritt, Overrides, leere Stifte)
```

---

## 3. Zusammenfassung aller Produkt- & Architekturentscheidungen

| Bereich | Entscheidung |
| :--- | :--- |
| **Unterstützte Buchtypen** | Ausschließlich *Hachette Coloriages Mystères* (1 horizontale Farbleiste mit quadratischen Farbfeldern am unteren Seitenrand). |
| **Buch-Aufbereitung** | Lokales Python-Skript mit Rand-/Median-Farbsampling (Aussparung des zentrierten Text-Zeichens) + Einzelzeichen-Erkennung (inkl. übersprungener Buchstaben wie `l`, `o`, `i`, `g`, `c`, `d`) + lokales HTML-Review-Tool zur Stichproben-Kontrolle und Schnellkorrektur. |
| **Motiv-Auswahl & Spoiler-Schutz** | Direkte Wahl über die Motiv-Nummer (`1–100`) per konfiguriertem Seiten-Offset pro Buch (z. B. Motiv 1 = PDF-Seite 4). Lösungsseiten am Buchende werden beim Auslesen komplett ignoriert. |
| **Stift-Daten & Import** | Reine lokale PC-Pipeline für Produkt-/Swatch-PNGs → fertige JSON-Dateien im Repo (kein In-App-Importer). Speziallogik für handausgemalte Swatch-Bögen wie `Ohuhu_120.png` (Sampling nur der oberen rechten Kreishälfte + Papier-Weißabgleich). |
| **Set-Kombination & Filter** | Mehrere Stift-Sets frei per Checkbox kombinierbar (Ergebnis zeigt immer Set-Name + Stift-Code). Einzelne Stifte lokal als „leer / deaktiviert“ markierbar; Sonderfarben (z. B. `metallic`, `neon`) optional ausschließbar. |
| **Matching-Logik** | **CIELAB + CIEDE2000 (Delta E 2000)**; unabhängiges Best-Match pro Farbfeld (Mehrfachverwendung desselben Stifts erlaubt) + sichtbares **Warn-Badge**, sobald ein Stift innerhalb desselben Motivs mehrfach zugewiesen wird. |
| **iPhone-UX & Fortschritt** | Zwei Ansichten pro Motiv: **Legenden-Ansicht** (`1..0, a..z`, pro Farbe als „fertig ausgemalt“ abhakbar) + **Stifte-raussuchen-Ansicht** (gruppiert nach Stift-Set & Code). Motiv-Status (`Offen` / `In Arbeit X/Y` / `Fertig`) & Buch-Übersicht. Manuelle Korrektur pro Motiv über Top-Alternativen mit direktem Split-Farbvergleich. |
| **Tech-Stack** | **PWA:** Vite + React + TypeScript + Tailwind CSS + `vite-plugin-pwa`. **PC-Skripte:** Python 3 (`PyMuPDF`, `Pillow`, `NumPy`). |
| **Offline & Persistenz** | **Full Precache** (App + `manifest.json` + alle Stift- & Buch-JSONs) im Service Worker + „Update verfügbar“-Banner bei neuen Deployments. User-State ausschließlich in **IndexedDB** (kein Backup-Export/-Import im MVP). |

---

## 4. Analyse der Referenzdaten & bekannte Edge Cases

### 4.1 Ausmalbuch-PDF (Referenz: *Disney Princesses – Coloriages Mystères*)
* **Format:** Reines Scan-PDF (130 Seiten, ~19,4 MB, ohne Text-Layer oder Vektordaten) mit leichtem Scan-Versatz und Bindungsrändern.
* **Seitenaufteilung:** Seiten 1–3 Cover/Titel, Seiten 4–103 Motivseiten (`1–100`), Seiten 104–128 Lösungsseiten (Spoiler), Seiten 129–130 Rückseite.
* **Legenden-Struktur:** Unten zentrierte einzelne Reihe aus ca. 12 bis 27 farbigen Quadraten.
* **Edge Cases:**
  1. **Nicht-lückenlose Zeichenfolge:** Standardreihe ist `1–9, 0, a–z`, aber verwechselbare Zeichen (`l`, `o`, oft `i`) sowie motivspezifische Buchstaben (z. B. `g`, `c`, `d`) werden übersprungen. Blindes Durchnummerieren ist daher fehlerhaft.
  2. **Zentrierter Text im Farbfeld:** Labels stehen in Weiß oder Schwarz mittig im Quadrat; auf einzelnen Seiten (z. B. Motiv 83) stehen zudem winzige Textbeschreibungen *unter* den Quadraten. Die Farbmessung darf daher niemals den naiven Gesamtdurchschnitt nehmen, sondern muss den Text über ein inneres Rand-/Ring-Sampling per Median herausfiltern.

### 4.2 Stift-Charts (Referenzen: `Infiart_240.png`, `Languo_90.png`, `Ohuhu_120.png`)
* **`Infiart_240.png`:** Digitales 15×16-Kreisraster (240 Farben), zweizeilige Codes im Kreis; enthält Spezialserien wie `M 01`–`M 12` (Metallic) sowie `F`/`FP` (Neon/Pastell). Farbsampling über äußeren Kreisring um den zentrierten Code.
* **`Languo_90.png`:** Digitales Rechteck-Raster (90 Farben), einzeilige Codes im Feld (`BG-902` etc.). Farbsampling über obere/untere Randstreifen des Feldes außerhalb des Textes.
* **`Ohuhu_120.png`:** Handausgemalter Swatch-Bogen (Acrylmarker) im 10×12-Raster. Jeder Kreis ist **diagonal geteilt** (oben rechts Farbe auf Papier, unten links schwarz mit Muster) und der Code steht *unter* dem Kreis (`R23 Ⓟ`). Erfordert ein gezieltes Polygon-/Masken-Sampling ausschließlich der oberen rechten Kreishälfte sowie einen **Weißabgleich gegen das umgebende Papierweiß**, damit die Werte gegenüber den digitalen Charts nicht systematisch abgedunkelt/verfärbt wirken.

---

## 5. Datenmodell

### 5.1 Statische JSON-Dateien (`public/data/`, via Service Worker gecacht)

#### `public/data/manifest.json`
```json
{
  "version": 1,
  "penSets": [
    { "id": "infiart-240", "name": "Infiart 240", "count": 240, "file": "pens/infiart-240.json" },
    { "id": "languo-90", "name": "Languo 90", "count": 90, "file": "pens/languo-90.json" },
    { "id": "ohuhu-120", "name": "Ohuhu 120 (Acryl)", "count": 120, "file": "pens/ohuhu-120.json" }
  ],
  "books": [
    { "id": "disney-princesses", "title": "Disney Princesses", "motifCount": 100, "file": "books/disney-princesses.json" }
  ]
}
```

#### `public/data/pens/<set-id>.json`
```json
{
  "id": "infiart-240",
  "name": "Infiart 240",
  "pens": [
    {
      "id": "infiart-240:R389",
      "code": "R 389",
      "hex": "#8B1538",
      "lab": [29.4, 48.2, 6.1],
      "tags": []
    },
    {
      "id": "infiart-240:M01",
      "code": "M 01",
      "hex": "#1B6B8A",
      "lab": [42.1, -14.8, -24.3],
      "tags": ["metallic"]
    }
  ]
}
```
*Hinweis:* `lab` (`[L*, a*, b*]`, D65/2°-Standardbeobachter) wird bereits in der Python-Pipeline vorberechnet, sodass das Matching in der App ohne sRGB→Lab-Umrechnung in wenigen Millisekunden läuft.

#### `public/data/books/<book-id>.json`
```json
{
  "id": "disney-princesses",
  "title": "Disney Princesses",
  "motifs": [
    {
      "number": 1,
      "swatches": [
        { "label": "1", "hex": "#1F1D1E", "lab": [11.2, 0.8, -0.3] },
        { "label": "2", "hex": "#5C5859", "lab": [37.9, 1.4, -0.2] }
      ]
    }
  ]
}
```

### 5.2 Lokaler Benutzerzustand (IndexedDB – Datenbank `color-matcher-db`)

| Store / Key | Struktur | Zweck |
| :--- | :--- | :--- |
| `kv` / `settings` | `{ activeSetIds: string[], excludedTags: string[] }` | Aktive Stift-Sets & ausgeblendete Sonderfarben-Tags (z. B. `["metallic", "neon"]`) |
| `kv` / `disabledPens` | `string[]` (Array von `pen.id`) | Einzelne als „leer / deaktiviert“ markierte Stifte |
| `motifProgress` / `<bookId>:<motifNr>` | `{ bookId: string, motifNumber: number, checkedLabels: string[], overrides: Record<string, string>, updatedAt: number }` | Abgehakte Legenden-Labels (`["1", "2"]`) und manuelle Stift-Korrekturen (`{ "5": "ohuhu-120:BR54" }`) |

---

## 6. Matching-Logik (CIEDE2000)

1. **Stift-Pool bilden:** Alle Stifte aus den aktiven `activeSetIds` laden, Stifte aus `disabledPens` sowie Stifte mit einem Tag aus `excludedTags` herausfiltern (Ausnahme: Ein manuell gesetzter Override bleibt auch sichtbar, erhält aber bei leerem/deaktiviertem Stift einen Hinweis).
2. **Distanzberechnung:** Für jedes Swatch-Feld eines Motivs die **CIEDE2000**-Distanz ($\Delta E_{00}$) zu jedem verfügbaren Stift berechnen.
3. **Best-Match & Alternativen:**
   * Primärvorschlag = Stift mit minimalem $\Delta E_{00}$ (sofern kein manueller Override gespeichert ist).
   * Top-$N$ Alternativen (z. B. Top 8 sortiert nach $\Delta E_{00}$) für das Split-Vergleichs-Modal vorhalten.
4. **Qualitäts-Ampel (Richtwerte für $\Delta E_{00}$):**
   * `<= 2.0`: Sehr guter Treffer (kaum unterscheidbar)
   * `2.0 – 5.0`: Guter Treffer (leichte Nuancen-Abweichung)
   * `5.0 – 10.0`: Akzeptabel (sichtbarer Unterschied)
   * `> 10.0`: Grobe Annäherung (Alternativen prüfen)
5. **Duplikat-Erkennung:** Wenn derselbe `pen.id` innerhalb desselben Motivs mehr als einmal aktiv zugewiesen ist (egal ob per Best-Match oder Override), erhält jedes betroffene Feld ein sichtbares **Duplikat-Warn-Badge** (z. B. „2× verwendet“) als Signal für die Nutzerin, ggf. auf eine Alternative auszuweichen.

---

## 7. Geplante Projektstruktur

```text
e:\code\color\
├── .gitignore                       # Schützt *.pdf, raw/, review_*.html, node_modules/, dist/
├── SPEC.md                          # Diese Spezifikation
├── IMPLEMENTATION_PLAN.md           # Phasenweiser Umsetzungsplan
├── scripts/                         # Lokale Python-Pipeline (auf PC)
│   ├── requirements.txt             # pymupdf, pillow, numpy
│   ├── color_utils.py               # sRGB -> CIELAB (D65), Weißabgleich, Median-Sampling
│   ├── extract_pens_infiart.py      # Infiart_240.png -> infiart-240.json + review HTML
│   ├── extract_pens_languo.py       # Languo_90.png -> languo-90.json + review HTML
│   ├── extract_pens_ohuhu.py        # Ohuhu_120.png -> ohuhu-120.json + review HTML
│   └── extract_book.py              # Hachette-PDF -> <book-id>.json + review HTML
├── raw/                             # (.gitignored) Lokale Quell-PDFs & -PNGs
├── public/
│   ├── data/                        # Generierte, committete JSON-Daten
│   │   ├── manifest.json
│   │   ├── pens/
│   │   └── books/
│   └── icons/                       # apple-touch-icon (180x180) & PWA-Icons (192, 512)
├── src/
│   ├── lib/
│   │   ├── ciede2000.ts             # Delta E 2000 Berechnung & Qualitäts-Ampel
│   │   ├── matcher.ts               # Best-Match, Duplikat-Erkennung, Top-N-Alternativen
│   │   ├── db.ts                    # Schlanker IndexedDB-Wrapper
│   │   ├── dataLoader.ts            # Lädt manifest/pens/books über import.meta.env.BASE_URL
│   │   └── types.ts                 # TypeScript-Interfaces
│   ├── components/                  # Buch- & Motivwahl, Legende, Einkaufsliste, Split-Modal, Stift-Manager, Update-Banner
│   ├── App.tsx
│   └── main.tsx
├── .github/workflows/deploy.yml     # Automatischer Build & Deploy auf GitHub Pages
├── index.html                       # iOS PWA Meta-Tags & viewport-fit=cover
├── vite.config.ts                   # base-Pfad + vite-plugin-pwa (Full Precache)
└── package.json
```

---

## 8. Technische Fallstricke & Schutzmaßnahmen

1. **GitHub Pages `base`-Pfad:** Bei Hosting unter `https://<user>.github.io/<repo>/` müssen `vite.config.ts` (`base: '/<repo>/'`), das Web-App-Manifest (`start_url`, `scope`) sowie alle `fetch`-Aufrufe (`${import.meta.env.BASE_URL}data/...`) konsistent konfiguriert sein – sonst schlägt das Offline-Caching auf iOS fehl.
2. **iOS Safari PWA-Besonderheiten:**
   * `apple-touch-icon` (180×180 PNG) und `<meta name="apple-mobile-web-app-capable" content="yes">` in `index.html`.
   * Safe-Area-Padding (`viewport-fit=cover`, `env(safe-area-inset-bottom)`) für iPhones mit Home-Indicator.
   * Touch-Targets mindestens `44×44 px` für bequemes Abhaken mit dem Finger beim Ausmalen.
   * Optionales `navigator.wakeLock.request('screen')` im Ausmal-Screen (mit Fallback/Ignorieren, falls nicht unterstützt), damit das Display beim Malen wach bleibt.
3. **Update-Mechanismus bei neuen Büchern/Stiften:** `vite-plugin-pwa` nutzt `registerType: 'prompt'` mit Full Precache auf `public/data/**/*.json`. Sobald ein neues Buch oder Stift-Set deployed wird, erkennt der Service Worker beim nächsten Online-Öffnen das Update und zeigt ein dezentes Banner „Neue Daten/Update verfügbar – Jetzt aktualisieren“.
4. **Urheberrechts- & Repo-Hygiene:** `.gitignore` blockiert konsequent `*.pdf`, `raw/`, temporäre Review-Dateien (`*review*.html`) und Rohbilder, sodass niemals urheberrechtlich geschützte Buchseiten ins öffentliche GitHub-Repository gepusht werden.
