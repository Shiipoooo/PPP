import type { Book, BookMeta, Manifest, PenSet, PenSetMeta } from './types';

let manifestPromise: Promise<Manifest> | null = null;
const penSetCache = new Map<string, Promise<PenSet>>();
const bookCache = new Map<string, Promise<Book>>();

/**
 * Resolves a relative path inside `public/data/` against the configured Vite base URL.
 */
export function resolveDataUrl(relativePath: string, baseUrl?: string): string {
  const rawBase = baseUrl ?? import.meta.env.BASE_URL ?? '/';
  const normalizedBase = rawBase.endsWith('/') ? rawBase : `${rawBase}/`;
  const cleanRelative = relativePath.replace(/^\/+/, '').replace(/^data\//, '');
  return `${normalizedBase}data/${cleanRelative}`;
}

/**
 * Clears all in-memory data promises (useful for tests or manual retries).
 */
export function clearDataCache(): void {
  manifestPromise = null;
  penSetCache.clear();
  bookCache.clear();
}

async function fetchJson<T>(url: string, label: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url);
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    throw new Error(`${label} konnte nicht geladen werden (${detail}).`);
  }

  if (!response.ok) {
    throw new Error(
      `${label} konnte nicht geladen werden (HTTP ${response.status}).`,
    );
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new Error(`${label} enthält ungültige JSON-Daten.`);
  }
}

/**
 * Loads `data/manifest.json` with in-memory caching and automatic cache eviction on failure.
 */
export function loadManifest(): Promise<Manifest> {
  if (manifestPromise) {
    return manifestPromise;
  }

  const url = resolveDataUrl('manifest.json');
  manifestPromise = fetchJson<Manifest>(url, 'Daten-Manifest').then((data) => {
    if (
      !data ||
      !Array.isArray(data.penSets) ||
      !Array.isArray(data.books)
    ) {
      throw new Error('Daten-Manifest hat ein unerwartetes Format.');
    }
    return data;
  }).catch((err) => {
    manifestPromise = null;
    throw err;
  });

  return manifestPromise;
}

/**
 * Loads a single pen set JSON file with in-memory caching.
 */
export function loadPenSet(meta: PenSetMeta): Promise<PenSet> {
  const cached = penSetCache.get(meta.id);
  if (cached) {
    return cached;
  }

  const url = resolveDataUrl(meta.file);
  const promise = fetchJson<PenSet>(url, `Stift-Set „${meta.name}“`)
    .then((data) => {
      if (!data || !Array.isArray(data.pens)) {
        throw new Error(`Stift-Set „${meta.name}“ hat ein unerwartetes Format.`);
      }
      return data;
    })
    .catch((err) => {
      penSetCache.delete(meta.id);
      throw err;
    });

  penSetCache.set(meta.id, promise);
  return promise;
}

/**
 * Loads all pen sets listed in the manifest in parallel.
 */
export function loadAllPenSets(manifest: Manifest): Promise<PenSet[]> {
  return Promise.all(manifest.penSets.map((meta) => loadPenSet(meta)));
}

/**
 * Loads a book JSON file with in-memory caching.
 */
export function loadBook(meta: BookMeta): Promise<Book> {
  const cached = bookCache.get(meta.id);
  if (cached) {
    return cached;
  }

  const url = resolveDataUrl(meta.file);
  const promise = fetchJson<Book>(url, `Buch „${meta.title}“`)
    .then((data) => {
      if (!data || !Array.isArray(data.motifs)) {
        throw new Error(`Buch „${meta.title}“ hat ein unerwartetes Format.`);
      }
      return data;
    })
    .catch((err) => {
      bookCache.delete(meta.id);
      throw err;
    });

  bookCache.set(meta.id, promise);
  return promise;
}
