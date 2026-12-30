import 'fake-indexeddb/auto';
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { clearDataCache } from './lib/dataLoader';
import { getSettings, resetDb, saveSettings } from './lib/db';
import type { Book, Manifest, PenSet } from './lib/types';

const mockUpdateServiceWorker = vi.fn().mockResolvedValue(undefined);
const mockSetNeedRefresh = vi.fn();
let mockNeedRefresh = false;

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [mockNeedRefresh, mockSetNeedRefresh],
    offlineReady: [false, vi.fn()],
    updateServiceWorker: mockUpdateServiceWorker,
  }),
}));

const TEST_MANIFEST: Manifest = {
  version: 1,
  penSets: [
    {
      id: 'infiart-240',
      name: 'Infiart 240',
      count: 2,
      file: 'pens/infiart-240.json',
    },
    {
      id: 'ohuhu-120',
      name: 'Ohuhu 120 (Acryl)',
      count: 2,
      file: 'pens/ohuhu-120.json',
    },
  ],
  books: [
    {
      id: 'disney-princesses',
      title: 'Disney Princesses',
      motifCount: 2,
      file: 'books/disney-princesses.json',
    },
    {
      id: 'petites-poupees',
      title: 'Petites Poupées',
      motifCount: 1,
      file: 'books/petites-poupees.json',
    },
  ],
};

const TEST_INFIART: PenSet = {
  id: 'infiart-240',
  name: 'Infiart 240',
  pens: [
    {
      id: 'infiart-240:BK1',
      code: 'BK 1',
      hex: '#22201C',
      lab: [12.5, 0.2, 4.1],
      tags: [],
    },
    {
      id: 'infiart-240:M01',
      code: 'M 01',
      hex: '#1B6B8A',
      lab: [42.1, -14.8, -24.3],
      tags: ['metallic'],
    },
  ],
};

const TEST_OHUHU: PenSet = {
  id: 'ohuhu-120',
  name: 'Ohuhu 120 (Acryl)',
  pens: [
    {
      id: 'ohuhu-120:R23',
      code: 'R 23',
      hex: '#8C1D40',
      lab: [30.0, 48.0, 6.0],
      tags: [],
    },
    {
      id: 'ohuhu-120:GY2',
      code: 'GY 2',
      hex: '#4A4E49',
      lab: [32.0, -2.5, 2.2],
      tags: [],
    },
  ],
};

const TEST_DISNEY_BOOK: Book = {
  id: 'disney-princesses',
  title: 'Disney Princesses',
  motifs: [
    {
      number: 1,
      swatches: [
        { label: '1', hex: '#23201A', lab: [12.38, 0.11, 4.6] },
        { label: '2', hex: '#484C47', lab: [31.81, -2.73, 2.41] },
      ],
    },
    {
      number: 2,
      swatches: [{ label: '1', hex: '#8C1D40', lab: [30.0, 48.0, 6.0] }],
    },
  ],
};

const TEST_POUPEES_BOOK: Book = {
  id: 'petites-poupees',
  title: 'Petites Poupées',
  motifs: [
    {
      number: 1,
      endNumber: 2,
      swatches: [
        { label: '1', hex: '#23201A', lab: [12.38, 0.11, 4.6] },
        { label: 'z', hex: '#484C47', lab: [31.81, -2.73, 2.41] },
        { label: 'Ψ', hex: '#1B6B8A', lab: [42.1, -14.8, -24.3] },
        { label: '≈', hex: '#8C1D40', lab: [30.0, 48.0, 6.0] },
      ],
    },
  ],
};

function stubDataFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('manifest.json')) {
        return new Response(JSON.stringify(TEST_MANIFEST), { status: 200 });
      }
      if (url.endsWith('pens/infiart-240.json')) {
        return new Response(JSON.stringify(TEST_INFIART), { status: 200 });
      }
      if (url.endsWith('pens/ohuhu-120.json')) {
        return new Response(JSON.stringify(TEST_OHUHU), { status: 200 });
      }
      if (url.endsWith('books/disney-princesses.json')) {
        return new Response(JSON.stringify(TEST_DISNEY_BOOK), { status: 200 });
      }
      if (url.endsWith('books/petites-poupees.json')) {
        return new Response(JSON.stringify(TEST_POUPEES_BOOK), { status: 200 });
      }
      return new Response('Not found', { status: 404 });
    }),
  );
}

describe('App Phase 5 UI & Persistence', () => {
  beforeEach(async () => {
    mockNeedRefresh = false;
    mockUpdateServiceWorker.mockClear();
    mockSetNeedRefresh.mockClear();
    clearDataCache();
    await resetDb();
    stubDataFetch();
  });

  afterEach(async () => {
    cleanup();
    clearDataCache();
    await resetDb();
    vi.unstubAllGlobals();
  });

  it('activates all pen sets on first start, renders books/motifs, and handles UpdateBanner', async () => {
    mockNeedRefresh = true;
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: 'Stift-Matcher' }),
      ).toBeInTheDocument();
    });

    expect(screen.getByText(/2\/2 Sets aktiv/)).toBeInTheDocument();
    expect(screen.getByLabelText('Buch auswählen')).toHaveValue(
      'disney-princesses',
    );
    expect(
      screen.getByRole('button', { name: /Motiv 1, Offen/ }),
    ).toBeInTheDocument();

    const stored = await getSettings();
    expect(stored.activeSetIds).toEqual(['infiart-240', 'ohuhu-120']);

    expect(
      screen.getByText('Neue Daten / Update verfügbar'),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole('button', { name: 'Jetzt aktualisieren' }),
    );
    expect(mockUpdateServiceWorker).toHaveBeenCalledWith(true);
  });

  it('supports motif workflow: Legend <-> Shopping list, checking off, Split-Modal override, empty pen, and reload persistence', async () => {
    render(<App />);

    const motif1Btn = await screen.findByRole('button', {
      name: /Motiv 1, Offen/,
    });
    fireEvent.click(motif1Btn);

    expect(
      await screen.findByRole('heading', { name: /Motiv #1/ }),
    ).toBeInTheDocument();
    expect(screen.getByText('BK 1')).toBeInTheDocument();
    expect(screen.getByText('GY 2')).toBeInTheDocument();

    // Check off swatch 1
    fireEvent.click(
      screen.getByRole('checkbox', { name: 'Farbe 1 als fertig markieren' }),
    );
    await waitFor(() => {
      expect(screen.getByText(/1 \/ 2 fertig/)).toBeInTheDocument();
    });

    // Switch to Shopping list ("Stifte raussuchen")
    fireEvent.click(screen.getByRole('tab', { name: 'Stifte raussuchen' }));
    const shoppingRegion = screen.getByLabelText('Stifte raussuchen');
    expect(within(shoppingRegion).getByText('BK 1')).toBeInTheDocument();
    expect(within(shoppingRegion).getByText('für 1')).toBeInTheDocument();
    expect(within(shoppingRegion).getByText('Fertig')).toBeInTheDocument();

    // Switch back to Legend and open Split-Compare modal for swatch 2
    fireEvent.click(screen.getByRole('tab', { name: 'Legende (1..z)' }));
    fireEvent.click(
      screen.getByRole('button', {
        name: 'Farbe 2 vergleichen und anpassen',
      }),
    );

    const dialog = await screen.findByRole('dialog');
    expect(
      within(dialog).getByText('Farbvergleich · Feld 2'),
    ).toBeInTheDocument();

    // Select an alternative pen (R 23)
    fireEvent.click(within(dialog).getByRole('button', { name: /R 23/ }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(await screen.findByText('Manuell')).toBeInTheDocument();
    expect(screen.getByText('R 23')).toBeInTheDocument();

    // Reopen modal and mark R 23 as empty
    fireEvent.click(
      screen.getByRole('button', {
        name: 'Farbe 2 vergleichen und anpassen',
      }),
    );
    const dialogAgain = await screen.findByRole('dialog');
    fireEvent.click(
      within(dialogAgain).getByRole('button', {
        name: 'Stift als leer markieren',
      }),
    );
    await waitFor(() => {
      expect(
        within(dialogAgain).getByText('Gewählter Stift leer / inaktiv'),
      ).toBeInTheDocument();
    });

    // Reset override back to best match
    fireEvent.click(
      within(dialogAgain).getByRole('button', {
        name: 'Auf Best-Match zurücksetzen',
      }),
    );
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(screen.queryByText('Manuell')).not.toBeInTheDocument();
    });
    expect(screen.getByText('GY 2')).toBeInTheDocument();

    // Unmount and remount to simulate full page reload & verify IndexedDB persistence
    cleanup();
    clearDataCache();
    render(<App />);

    const motif1InProgress = await screen.findByRole('button', {
      name: /Motiv 1, In Arbeit 1 von 2/,
    });
    expect(motif1InProgress).toBeInTheDocument();

    // Filter pills on HomeScreen
    fireEvent.click(screen.getByRole('button', { name: /In Arbeit \(1\)/ }));
    expect(
      screen.getByRole('button', { name: /Motiv 1, In Arbeit 1 von 2/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Motiv 2/ }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Fertig \(0\)/ }));
    expect(
      screen.getByText('Keine Motive für diesen Filter gefunden.'),
    ).toBeInTheDocument();
  });

  it('shows empty-sets warning when user disabled all pen sets and allows re-enabling in Meine Stifte', async () => {
    await saveSettings({ activeSetIds: [], excludedTags: [] });
    render(<App />);

    expect(
      await screen.findByText('Keine Stift-Sets aktiviert'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Stift-Sets öffnen' }));
    expect(
      await screen.findByRole('heading', { name: 'Meine Stifte' }),
    ).toBeInTheDocument();

    const infiartCheckbox = screen.getByRole('checkbox', {
      name: /Infiart 240/,
    });
    expect(infiartCheckbox).not.toBeChecked();
    fireEvent.click(infiartCheckbox);

    fireEvent.click(screen.getByRole('button', { name: 'Zurück' }));
    await waitFor(() => {
      expect(
        screen.queryByText('Keine Stift-Sets aktiviert'),
      ).not.toBeInTheDocument();
    });
    expect(screen.getByText(/1\/2 Sets aktiv/)).toBeInTheDocument();
  });

  it('supports double-page spread motifs and extended Unicode symbol labels', async () => {
    render(<App />);

    const bookSelect = await screen.findByLabelText('Buch auswählen');
    fireEvent.change(bookSelect, { target: { value: 'petites-poupees' } });

    expect(
      await screen.findByRole('button', { name: /Motiv 1–2, Offen/ }),
    ).toBeInTheDocument();

    const searchInput = screen.getByLabelText('Motiv-Nummer suchen oder öffnen');
    fireEvent.change(searchInput, { target: { value: '2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Öffnen' }));

    expect(
      await screen.findByRole('heading', { name: /Motiv #1–2/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('checkbox', { name: 'Farbe Ψ als fertig markieren' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('checkbox', { name: 'Farbe ≈ als fertig markieren' }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole('checkbox', { name: 'Farbe Ψ als fertig markieren' }),
    );
    await waitFor(() => {
      expect(screen.getByText(/1 \/ 4 fertig/)).toBeInTheDocument();
    });

    cleanup();
    clearDataCache();
    render(<App />);

    const reloadedSelect = await screen.findByLabelText('Buch auswählen');
    fireEvent.change(reloadedSelect, { target: { value: 'petites-poupees' } });
    expect(
      await screen.findByRole('button', { name: /Motiv 1–2, In Arbeit 1 von 4/ }),
    ).toBeInTheDocument();
  });

  it('assigns distinct pens to identical swatches on the same page and hides used pens from alternatives', async () => {
    const duplicateSwatchBook: Book = {
      id: 'disney-princesses',
      title: 'Disney Princesses',
      motifs: [
        {
          number: 1,
          swatches: [
            { label: '1', hex: '#23201A', lab: [12.38, 0.11, 4.6] },
            { label: '2', hex: '#23201A', lab: [12.38, 0.11, 4.6] },
          ],
        },
      ],
    };

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('manifest.json')) {
          return new Response(JSON.stringify(TEST_MANIFEST), { status: 200 });
        }
        if (url.endsWith('pens/infiart-240.json')) {
          return new Response(JSON.stringify(TEST_INFIART), { status: 200 });
        }
        if (url.endsWith('pens/ohuhu-120.json')) {
          return new Response(JSON.stringify(TEST_OHUHU), { status: 200 });
        }
        if (url.endsWith('books/disney-princesses.json')) {
          return new Response(JSON.stringify(duplicateSwatchBook), {
            status: 200,
          });
        }
        return new Response('Not found', { status: 404 });
      }),
    );

    render(<App />);

    const motif1Btn = await screen.findByRole('button', {
      name: /Motiv 1, Offen/,
    });
    fireEvent.click(motif1Btn);

    expect(
      await screen.findByRole('heading', { name: /Motiv #1/ }),
    ).toBeInTheDocument();

    // Two distinct pens assigned, no duplicate badge
    expect(screen.getByText('BK 1')).toBeInTheDocument();
    expect(screen.getByText('GY 2')).toBeInTheDocument();
    expect(screen.queryByText(/× verwendet/)).not.toBeInTheDocument();

    // Opening SplitCompareModal for swatch 1 should not offer GY 2 (assigned to swatch 2)
    fireEvent.click(
      screen.getByRole('button', {
        name: 'Farbe 1 vergleichen und anpassen',
      }),
    );
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Farbvergleich · Feld 1')).toBeInTheDocument();
    expect(
      within(dialog).queryByRole('button', { name: /GY 2/ }),
    ).not.toBeInTheDocument();
  });

  it('marks all colors done via the Done button, moves motif to Fertig, persists reload, and supports undo', async () => {
    render(<App />);

    fireEvent.click(
      await screen.findByRole('button', { name: /Motiv 1, Offen/ }),
    );
    expect(
      await screen.findByRole('heading', { name: /Motiv #1/ }),
    ).toBeInTheDocument();

    // Mark color 1 individually first (partial progress)
    fireEvent.click(
      screen.getByRole('checkbox', { name: 'Farbe 1 als fertig markieren' }),
    );
    await waitFor(() => {
      expect(screen.getByText(/1 \/ 2 fertig/)).toBeInTheDocument();
    });

    // Click Done button to complete the whole page
    fireEvent.click(
      screen.getByRole('button', { name: '✓ Fertig – Alle Farben abhaken' }),
    );
    await waitFor(() => {
      expect(screen.getByText(/2 \/ 2 fertig/)).toBeInTheDocument();
    });
    expect(screen.getByText('✓ Seite fertig')).toBeInTheDocument();

    // Navigate back via completion bar button and confirm it's in Fertig
    fireEvent.click(screen.getByRole('button', { name: 'Zur Übersicht' }));
    expect(
      await screen.findByRole('button', { name: /Motiv 1, Fertig/ }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Fertig \(1\)/ }));
    expect(
      screen.getByRole('button', { name: /Motiv 1, Fertig/ }),
    ).toBeInTheDocument();

    // Reload and verify persistence
    cleanup();
    clearDataCache();
    render(<App />);
    fireEvent.click(await screen.findByRole('button', { name: /Fertig \(1\)/ }));
    expect(
      screen.getByRole('button', { name: /Motiv 1, Fertig/ }),
    ).toBeInTheDocument();

    // Open motif 2 (open), mark done, then undo back to 0 / 1
    fireEvent.click(screen.getByRole('button', { name: /Alle \(2\)/ }));
    fireEvent.click(screen.getByRole('button', { name: /Motiv 2, Offen/ }));
    fireEvent.click(
      await screen.findByRole('button', {
        name: '✓ Fertig – Alle Farben abhaken',
      }),
    );
    await waitFor(() => {
      expect(screen.getByText('✓ Seite fertig')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: 'Rückgängig' }));
    await waitFor(() => {
      expect(screen.getByText(/0 \/ 1 fertig/)).toBeInTheDocument();
    });
    expect(
      screen.getByRole('button', { name: '✓ Fertig – Alle Farben abhaken' }),
    ).toBeInTheDocument();
  });

  it('shows only black pens for swatch 1 and displays empty-black warning when disabled', async () => {
    render(<App />);

    fireEvent.click(
      await screen.findByRole('button', { name: /Motiv 1, Offen/ }),
    );
    expect(
      await screen.findByRole('heading', { name: /Motiv #1/ }),
    ).toBeInTheDocument();

    // Open SplitCompareModal for swatch 1 (black)
    fireEvent.click(
      screen.getByRole('button', {
        name: 'Farbe 1 vergleichen und anpassen',
      }),
    );
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Farbvergleich · Feld 1')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: /BK 1/ })).toBeInTheDocument();
    expect(
      within(dialog).queryByRole('button', { name: /GY 2/ }),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole('button', { name: /R 23/ }),
    ).not.toBeInTheDocument();

    // Mark BK 1 as empty and close modal
    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Stift als leer markieren',
      }),
    );
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Vergleich schließen' }),
    );

    await waitFor(() => {
      expect(
        screen.getAllByText('Kein schwarzer Stift verfügbar').length,
      ).toBeGreaterThanOrEqual(1);
    });
    expect(
      screen.getByText(/Für Farbe 1 werden nur schwarze Stifte verwendet/),
    ).toBeInTheDocument();
  });
});
