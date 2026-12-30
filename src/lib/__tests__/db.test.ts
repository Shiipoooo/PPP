import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import {
  clearMotifOverride,
  closeDb,
  getAllBookProgress,
  getDisabledPens,
  getMotifProgress,
  getSettings,
  resetDb,
  saveSettings,
  setCheckedLabels,
  setMotifOverride,
  toggleCheckedLabel,
  toggleDisabledPen,
} from '../db';

describe('IndexedDB persistence layer (db.ts)', () => {
  beforeEach(async () => {
    await resetDb();
  });

  afterEach(async () => {
    await resetDb();
  });

  it('returns clean default values when the database is empty', async () => {
    const settings = await getSettings();
    const disabledPens = await getDisabledPens();
    const motifProgress = await getMotifProgress('disney-princesses', 1);
    const bookProgress = await getAllBookProgress('disney-princesses');

    expect(settings).toEqual({
      activeSetIds: [],
      excludedTags: [],
    });
    expect(disabledPens).toEqual([]);
    expect(motifProgress).toEqual({
      bookId: 'disney-princesses',
      motifNumber: 1,
      checkedLabels: [],
      overrides: {},
      updatedAt: 0,
    });
    expect(bookProgress).toEqual([]);
  });

  it('saves and reloads user settings across connection close', async () => {
    await saveSettings({
      activeSetIds: ['infiart-240', 'ohuhu-120'],
      excludedTags: ['metallic'],
    });

    await closeDb();

    const loaded = await getSettings();
    expect(loaded).toEqual({
      activeSetIds: ['infiart-240', 'ohuhu-120'],
      excludedTags: ['metallic'],
    });
  });

  it('toggles disabled pens idempotently and persists state', async () => {
    expect(await toggleDisabledPen('infiart-240:R389')).toEqual([
      'infiart-240:R389',
    ]);
    expect(await toggleDisabledPen('ohuhu-120:R23')).toEqual([
      'infiart-240:R389',
      'ohuhu-120:R23',
    ]);
    expect(await toggleDisabledPen('infiart-240:R389')).toEqual([
      'ohuhu-120:R23',
    ]);

    await closeDb();
    expect(await getDisabledPens()).toEqual(['ohuhu-120:R23']);
  });

  it('toggles checked labels on a motif and updates updatedAt', async () => {
    const first = await toggleCheckedLabel('disney-princesses', 5, '1');
    expect(first.checkedLabels).toEqual(['1']);
    expect(first.updatedAt).toBeGreaterThan(0);

    const second = await toggleCheckedLabel('disney-princesses', 5, 'a');
    expect(second.checkedLabels).toEqual(['1', 'a']);

    const third = await toggleCheckedLabel('disney-princesses', 5, '1');
    expect(third.checkedLabels).toEqual(['a']);

    const reloaded = await getMotifProgress('disney-princesses', 5);
    expect(reloaded.checkedLabels).toEqual(['a']);
  });

  it('sets checked labels atomically, deduplicates, preserves overrides, and persists across reload', async () => {
    await setMotifOverride('disney-princesses', 7, '2', 'ohuhu-120:120');

    const bulk = await setCheckedLabels('disney-princesses', 7, [
      '1',
      '2',
      '1',
      '3',
    ]);
    expect(bulk.checkedLabels).toEqual(['1', '2', '3']);
    expect(bulk.overrides).toEqual({ '2': 'ohuhu-120:120' });
    expect(bulk.updatedAt).toBeGreaterThan(0);

    const restored = await setCheckedLabels('disney-princesses', 7, ['2']);
    expect(restored.checkedLabels).toEqual(['2']);
    expect(restored.overrides).toEqual({ '2': 'ohuhu-120:120' });

    await closeDb();
    const persisted = await getMotifProgress('disney-princesses', 7);
    expect(persisted.checkedLabels).toEqual(['2']);
    expect(persisted.overrides).toEqual({ '2': 'ohuhu-120:120' });
  });

  it('sets and clears motif overrides while preserving checked labels', async () => {
    await toggleCheckedLabel('disney-princesses', 12, '1');
    const withOverride = await setMotifOverride(
      'disney-princesses',
      12,
      '5',
      'ohuhu-120:BR54',
    );

    expect(withOverride.checkedLabels).toEqual(['1']);
    expect(withOverride.overrides).toEqual({ '5': 'ohuhu-120:BR54' });

    const withSecondOverride = await setMotifOverride(
      'disney-princesses',
      12,
      '6',
      'languo-90:BG-902',
    );
    expect(withSecondOverride.overrides).toEqual({
      '5': 'ohuhu-120:BR54',
      '6': 'languo-90:BG-902',
    });

    const cleared = await clearMotifOverride('disney-princesses', 12, '5');
    expect(cleared.overrides).toEqual({ '6': 'languo-90:BG-902' });
    expect(cleared.checkedLabels).toEqual(['1']);

    await closeDb();
    const persisted = await getMotifProgress('disney-princesses', 12);
    expect(persisted.overrides).toEqual({ '6': 'languo-90:BG-902' });
    expect(persisted.checkedLabels).toEqual(['1']);
  });

  it('loads all progress entries for a single book sorted by motifNumber', async () => {
    await toggleCheckedLabel('disney-princesses', 20, '2');
    await toggleCheckedLabel('disney-princesses', 3, '1');
    await setMotifOverride('disney-princesses', 10, '4', 'infiart-240:R389');
    await toggleCheckedLabel('petites-poupees', 1, '1');

    const disneyProgress = await getAllBookProgress('disney-princesses');
    expect(disneyProgress.map((p) => p.motifNumber)).toEqual([3, 10, 20]);
    expect(disneyProgress.every((p) => p.bookId === 'disney-princesses')).toBe(
      true,
    );

    const poupeesProgress = await getAllBookProgress('petites-poupees');
    expect(poupeesProgress.map((p) => p.motifNumber)).toEqual([1]);
  });
});
