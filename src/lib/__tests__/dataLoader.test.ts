import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  clearDataCache,
  loadAllPenSets,
  loadBook,
  loadManifest,
  resolveDataUrl,
} from '../dataLoader';
import type { Book, Manifest, PenSet } from '../types';

const SAMPLE_MANIFEST: Manifest = {
  version: 1,
  penSets: [
    {
      id: 'infiart-240',
      name: 'Infiart 240',
      count: 1,
      file: 'pens/infiart-240.json',
    },
  ],
  books: [
    {
      id: 'disney-princesses',
      title: 'Disney Princesses',
      motifCount: 1,
      file: 'books/disney-princesses.json',
    },
  ],
};

const SAMPLE_PEN_SET: PenSet = {
  id: 'infiart-240',
  name: 'Infiart 240',
  pens: [
    {
      id: 'infiart-240:R389',
      code: 'R 389',
      hex: '#830A3F',
      lab: [27.85, 49.87, 3.05],
      tags: [],
    },
  ],
};

const SAMPLE_BOOK: Book = {
  id: 'disney-princesses',
  title: 'Disney Princesses',
  motifs: [
    {
      number: 1,
      swatches: [{ label: '1', hex: '#23201A', lab: [12.38, 0.11, 4.6] }],
    },
  ],
};

describe('dataLoader', () => {
  beforeEach(() => {
    clearDataCache();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    clearDataCache();
  });

  it('resolves data URLs consistently for root and subpath base URLs', () => {
    expect(resolveDataUrl('manifest.json', '/')).toBe('/data/manifest.json');
    expect(resolveDataUrl('/pens/infiart-240.json', '/')).toBe(
      '/data/pens/infiart-240.json',
    );
    expect(resolveDataUrl('manifest.json', '/color/')).toBe(
      '/color/data/manifest.json',
    );
    expect(resolveDataUrl('books/disney-princesses.json', '/color')).toBe(
      '/color/data/books/disney-princesses.json',
    );
  });

  it('caches manifest, pen sets, and books in memory', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('manifest.json')) {
        return new Response(JSON.stringify(SAMPLE_MANIFEST), { status: 200 });
      }
      if (url.endsWith('pens/infiart-240.json')) {
        return new Response(JSON.stringify(SAMPLE_PEN_SET), { status: 200 });
      }
      if (url.endsWith('books/disney-princesses.json')) {
        return new Response(JSON.stringify(SAMPLE_BOOK), { status: 200 });
      }
      return new Response('Not found', { status: 404 });
    });
    vi.stubGlobal('fetch', fetchMock);

    const m1 = await loadManifest();
    const m2 = await loadManifest();
    expect(m1).toEqual(SAMPLE_MANIFEST);
    expect(m2).toBe(m1);

    const sets1 = await loadAllPenSets(m1);
    const sets2 = await loadAllPenSets(m1);
    expect(sets1).toEqual([SAMPLE_PEN_SET]);
    expect(sets2[0]).toBe(sets1[0]);

    const b1 = await loadBook(m1.books[0]);
    const b2 = await loadBook(m1.books[0]);
    expect(b1).toEqual(SAMPLE_BOOK);
    expect(b2).toBe(b1);

    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('evicts failed requests from cache so subsequent retries succeed', async () => {
    let shouldFail = true;
    const fetchMock = vi.fn(async () => {
      if (shouldFail) {
        return new Response('Server error', { status: 500 });
      }
      return new Response(JSON.stringify(SAMPLE_MANIFEST), { status: 200 });
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(loadManifest()).rejects.toThrow('HTTP 500');

    shouldFail = false;
    const manifest = await loadManifest();
    expect(manifest).toEqual(SAMPLE_MANIFEST);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
