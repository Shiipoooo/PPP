import type { MotifProgress, UserSettings } from './types';

export const DB_NAME = 'color-matcher-db';
export const DB_VERSION = 1;
export const KV_STORE = 'kv';
export const MOTIF_PROGRESS_STORE = 'motifProgress';
export const BOOK_ID_INDEX = 'bookId';

const SETTINGS_KEY = 'settings';
const DISABLED_PENS_KEY = 'disabledPens';

interface StoredMotifProgress extends MotifProgress {
  id: string;
}

const DEFAULT_SETTINGS: UserSettings = {
  activeSetIds: [],
  excludedTags: [],
};

let dbPromise: Promise<IDBDatabase> | null = null;

function createDefaultMotifProgress(
  bookId: string,
  motifNumber: number,
): MotifProgress {
  return {
    bookId,
    motifNumber,
    checkedLabels: [],
    overrides: {},
    updatedAt: 0,
  };
}

function motifProgressKey(bookId: string, motifNumber: number): string {
  return `${bookId}:${motifNumber}`;
}

function stripProgressKey(record: StoredMotifProgress): MotifProgress {
  return {
    bookId: record.bookId,
    motifNumber: record.motifNumber,
    checkedLabels: [...record.checkedLabels],
    overrides: { ...record.overrides },
    updatedAt: record.updatedAt,
  };
}

function requestToPromise<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function transactionDone(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error ?? new Error('IndexedDB transaction aborted'));
  });
}

function openDb(): Promise<IDBDatabase> {
  if (dbPromise !== null) {
    return dbPromise;
  }

  dbPromise = new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);

    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(KV_STORE)) {
        db.createObjectStore(KV_STORE);
      }
      if (!db.objectStoreNames.contains(MOTIF_PROGRESS_STORE)) {
        const progressStore = db.createObjectStore(MOTIF_PROGRESS_STORE, {
          keyPath: 'id',
        });
        progressStore.createIndex(BOOK_ID_INDEX, 'bookId', { unique: false });
      }
    };

    request.onsuccess = () => {
      const db = request.result;
      db.onversionchange = () => {
        db.close();
        dbPromise = null;
      };
      resolve(db);
    };

    request.onerror = () => {
      dbPromise = null;
      reject(request.error);
    };

    request.onblocked = () => {
      dbPromise = null;
      reject(new Error('IndexedDB open blocked'));
    };
  });

  return dbPromise;
}

/**
 * Closes the cached IndexedDB connection, if open.
 */
export async function closeDb(): Promise<void> {
  if (dbPromise === null) {
    return;
  }
  const current = dbPromise;
  dbPromise = null;
  try {
    const db = await current;
    db.close();
  } catch {
    // Ignore errors from a failed open attempt.
  }
}

/**
 * Closes the connection and deletes the database (useful for tests).
 */
export async function resetDb(): Promise<void> {
  await closeDb();
  await new Promise<void>((resolve, reject) => {
    const request = indexedDB.deleteDatabase(DB_NAME);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error('IndexedDB delete blocked'));
  });
}

/**
 * Loads raw user settings from IndexedDB, returning null when no settings have been saved yet.
 */
export async function getStoredSettings(): Promise<UserSettings | null> {
  const db = await openDb();
  const tx = db.transaction(KV_STORE, 'readonly');
  const store = tx.objectStore(KV_STORE);
  const result = await requestToPromise<UserSettings | undefined>(
    store.get(SETTINGS_KEY),
  );
  await transactionDone(tx);

  if (!result) {
    return null;
  }

  return {
    activeSetIds: [...(result.activeSetIds ?? [])],
    excludedTags: [...(result.excludedTags ?? [])],
    ...(result.knownSetIds !== undefined
      ? { knownSetIds: [...result.knownSetIds] }
      : {}),
  };
}

/**
 * Loads user settings from IndexedDB, returning defaults if none are stored yet.
 */
export async function getSettings(): Promise<UserSettings> {
  const stored = await getStoredSettings();
  if (!stored) {
    return {
      activeSetIds: [...DEFAULT_SETTINGS.activeSetIds],
      excludedTags: [...DEFAULT_SETTINGS.excludedTags],
    };
  }
  return stored;
}

/**
 * Persists user settings into IndexedDB.
 */
export async function saveSettings(settings: UserSettings): Promise<void> {
  const db = await openDb();
  const tx = db.transaction(KV_STORE, 'readwrite');
  const store = tx.objectStore(KV_STORE);
  const cloned: UserSettings = {
    activeSetIds: [...settings.activeSetIds],
    excludedTags: [...settings.excludedTags],
    ...(settings.knownSetIds !== undefined
      ? { knownSetIds: [...settings.knownSetIds] }
      : {}),
  };
  store.put(cloned, SETTINGS_KEY);
  await transactionDone(tx);
}

/**
 * Loads the list of disabled/empty pen IDs from IndexedDB.
 */
export async function getDisabledPens(): Promise<string[]> {
  const db = await openDb();
  const tx = db.transaction(KV_STORE, 'readonly');
  const store = tx.objectStore(KV_STORE);
  const result = await requestToPromise<string[] | undefined>(
    store.get(DISABLED_PENS_KEY),
  );
  await transactionDone(tx);
  return result ? [...result] : [];
}

/**
 * Toggles a pen ID in the disabledPens list and returns the updated list.
 */
export async function toggleDisabledPen(penId: string): Promise<string[]> {
  const db = await openDb();
  const tx = db.transaction(KV_STORE, 'readwrite');
  const store = tx.objectStore(KV_STORE);
  const current =
    (await requestToPromise<string[] | undefined>(
      store.get(DISABLED_PENS_KEY),
    )) ?? [];

  const next = current.includes(penId)
    ? current.filter((id) => id !== penId)
    : [...current, penId];

  store.put(next, DISABLED_PENS_KEY);
  await transactionDone(tx);
  return [...next];
}

/**
 * Loads progress for a single motif, returning clean defaults if none exists yet.
 */
export async function getMotifProgress(
  bookId: string,
  motifNumber: number,
): Promise<MotifProgress> {
  const db = await openDb();
  const tx = db.transaction(MOTIF_PROGRESS_STORE, 'readonly');
  const store = tx.objectStore(MOTIF_PROGRESS_STORE);
  const record = await requestToPromise<StoredMotifProgress | undefined>(
    store.get(motifProgressKey(bookId, motifNumber)),
  );
  await transactionDone(tx);

  return record
    ? stripProgressKey(record)
    : createDefaultMotifProgress(bookId, motifNumber);
}

/**
 * Loads all stored motif progress entries for a given book, sorted by motifNumber ascending.
 */
export async function getAllBookProgress(
  bookId: string,
): Promise<MotifProgress[]> {
  const db = await openDb();
  const tx = db.transaction(MOTIF_PROGRESS_STORE, 'readonly');
  const store = tx.objectStore(MOTIF_PROGRESS_STORE);
  const index = store.index(BOOK_ID_INDEX);
  const records = await requestToPromise<StoredMotifProgress[]>(
    index.getAll(bookId),
  );
  await transactionDone(tx);

  return records
    .map(stripProgressKey)
    .sort((a, b) => a.motifNumber - b.motifNumber);
}

async function mutateMotifProgress(
  bookId: string,
  motifNumber: number,
  updater: (progress: MotifProgress) => MotifProgress,
): Promise<MotifProgress> {
  const db = await openDb();
  const tx = db.transaction(MOTIF_PROGRESS_STORE, 'readwrite');
  const store = tx.objectStore(MOTIF_PROGRESS_STORE);
  const id = motifProgressKey(bookId, motifNumber);
  const existing = await requestToPromise<StoredMotifProgress | undefined>(
    store.get(id),
  );

  const base = existing
    ? stripProgressKey(existing)
    : createDefaultMotifProgress(bookId, motifNumber);

  const updated = updater(base);
  const stored: StoredMotifProgress = {
    id,
    bookId: updated.bookId,
    motifNumber: updated.motifNumber,
    checkedLabels: [...updated.checkedLabels],
    overrides: { ...updated.overrides },
    updatedAt: updated.updatedAt,
  };

  store.put(stored);
  await transactionDone(tx);
  return stripProgressKey(stored);
}

/**
 * Toggles a swatch label in a motif's checkedLabels list and returns the updated progress.
 */
export async function toggleCheckedLabel(
  bookId: string,
  motifNumber: number,
  label: string,
): Promise<MotifProgress> {
  return mutateMotifProgress(bookId, motifNumber, (progress) => {
    const checkedLabels = progress.checkedLabels.includes(label)
      ? progress.checkedLabels.filter((item) => item !== label)
      : [...progress.checkedLabels, label];

    return {
      ...progress,
      checkedLabels,
      updatedAt: Date.now(),
    };
  });
}

/**
 * Replaces a motif's checkedLabels list atomically (deduplicated) and returns the updated progress.
 */
export async function setCheckedLabels(
  bookId: string,
  motifNumber: number,
  labels: string[],
): Promise<MotifProgress> {
  const uniqueLabels = Array.from(new Set(labels));
  return mutateMotifProgress(bookId, motifNumber, (progress) => ({
    ...progress,
    checkedLabels: uniqueLabels,
    updatedAt: Date.now(),
  }));
}

/**
 * Sets or updates a manual pen override for a swatch label in a motif.
 */
export async function setMotifOverride(
  bookId: string,
  motifNumber: number,
  label: string,
  penId: string,
): Promise<MotifProgress> {
  return mutateMotifProgress(bookId, motifNumber, (progress) => ({
    ...progress,
    overrides: {
      ...progress.overrides,
      [label]: penId,
    },
    updatedAt: Date.now(),
  }));
}

/**
 * Removes a manual pen override for a swatch label in a motif.
 */
export async function clearMotifOverride(
  bookId: string,
  motifNumber: number,
  label: string,
): Promise<MotifProgress> {
  return mutateMotifProgress(bookId, motifNumber, (progress) => {
    const overrides = { ...progress.overrides };
    delete overrides[label];
    return {
      ...progress,
      overrides,
      updatedAt: Date.now(),
    };
  });
}
