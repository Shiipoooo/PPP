import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  buildShoppingList,
  comparePenCodes,
  isBlackLab,
  isBlackOnlySwatch,
  isBlackPen,
  matchMotif,
} from '../matcher';
import type { Book, Manifest, Pen, PenSet, Swatch } from '../types';

function makePen(
  setId: string,
  code: string,
  lab: [number, number, number],
  tags: string[] = [],
): Pen {
  const id = `${setId}:${code.replace(/\s+/g, '')}`;
  return {
    id,
    code,
    hex: '#808080',
    lab,
    tags,
  };
}

function makeSwatch(label: string, lab: [number, number, number]): Swatch {
  return {
    label,
    hex: '#808080',
    lab,
  };
}

describe('matchMotif', () => {
  const setA: PenSet = {
    id: 'set-a',
    name: 'Infiart 240',
    pens: [
      makePen('set-a', 'R 1', [50, 40, 20]),
      makePen('set-a', 'R 2', [50.5, 40.2, 20.1]),
      makePen('set-a', 'R 10', [52, 41, 22]),
      makePen('set-a', 'M 01', [42, -15, -24], ['metallic']),
      makePen('set-a', 'FP 04', [66, 48, -5], ['neon']),
      makePen('set-a', 'B 1', [30, 5, -40]),
      makePen('set-a', 'B 2', [33, 6, -38]),
      makePen('set-a', 'G 1', [55, -35, 25]),
      makePen('set-a', 'G 2', [58, -33, 27]),
      makePen('set-a', 'Y 1', [85, -5, 75]),
    ],
  };

  const setB: PenSet = {
    id: 'set-b',
    name: 'Ohuhu 120',
    pens: [
      makePen('set-b', 'O 1', [50.1, 40, 20]),
      makePen('set-b', 'O 2', [20, 0, 0]),
    ],
  };

  it('selects best match and sorts up to 8 alternatives by ascending deltaE', () => {
    const swatches = [makeSwatch('1', [50, 40, 20])];

    const results = matchMotif(swatches, {
      penSets: [setA, setB],
      activeSetIds: ['set-a', 'set-b'],
    });

    expect(results).toHaveLength(1);
    const match = results[0];
    expect(match.pen?.id).toBe('set-a:R1');
    expect(match.penSetId).toBe('set-a');
    expect(match.penSetName).toBe('Infiart 240');
    expect(match.deltaE).toBe(0);
    expect(match.quality).toBe('excellent');
    expect(match.isOverride).toBe(false);
    expect(match.isOverrideUnavailable).toBe(false);
    expect(match.usageCount).toBe(1);
    expect(match.isDuplicate).toBe(false);

    expect(match.alternatives).toHaveLength(8);
    expect(match.alternatives[0].pen.id).toBe('set-a:R1');
    expect(match.alternatives[1].pen.id).toBe('set-b:O1');

    for (let i = 1; i < match.alternatives.length; i++) {
      expect(match.alternatives[i].deltaE).toBeGreaterThanOrEqual(
        match.alternatives[i - 1].deltaE,
      );
    }
  });

  it('assigns unique pens per motif, respects manual overrides, and still annotates explicit duplicate overrides', () => {
    const swatches = [
      makeSwatch('1', [50, 40, 20]),
      makeSwatch('2', [50.02, 40, 20]),
      makeSwatch('3', [30, 5, -40]),
      makeSwatch('4', [85, -5, 75]),
    ];

    // 1 & 2 are nearly identical, 4 manually reserves B1 so 3 must avoid B1.
    const uniqueResults = matchMotif(swatches, {
      penSets: [setA],
      activeSetIds: ['set-a'],
      overrides: {
        '4': 'set-a:B1',
      },
    });

    expect(uniqueResults[0].pen?.id).not.toBe(uniqueResults[1].pen?.id);
    expect(uniqueResults[0].usageCount).toBe(1);
    expect(uniqueResults[0].isDuplicate).toBe(false);
    expect(uniqueResults[1].usageCount).toBe(1);
    expect(uniqueResults[1].isDuplicate).toBe(false);

    expect(uniqueResults[3].pen?.id).toBe('set-a:B1');
    expect(uniqueResults[3].isOverride).toBe(true);
    expect(uniqueResults[3].usageCount).toBe(1);
    expect(uniqueResults[3].isDuplicate).toBe(false);

    expect(uniqueResults[2].pen?.id).toBe('set-a:B2');
    expect(uniqueResults[2].usageCount).toBe(1);
    expect(uniqueResults[2].isDuplicate).toBe(false);

    // Explicit duplicate manual overrides remain visible and annotated.
    const duplicateOverrideResults = matchMotif(swatches, {
      penSets: [setA],
      activeSetIds: ['set-a'],
      overrides: {
        '3': 'set-a:B1',
        '4': 'set-a:B1',
      },
    });

    expect(duplicateOverrideResults[2].pen?.id).toBe('set-a:B1');
    expect(duplicateOverrideResults[3].pen?.id).toBe('set-a:B1');
    expect(duplicateOverrideResults[2].usageCount).toBe(2);
    expect(duplicateOverrideResults[2].isDuplicate).toBe(true);
    expect(duplicateOverrideResults[3].usageCount).toBe(2);
    expect(duplicateOverrideResults[3].isDuplicate).toBe(true);
    expect(
      duplicateOverrideResults[2].alternatives.map((a) => a.pen.id),
    ).not.toContain('set-a:B1');
    expect(
      duplicateOverrideResults[3].alternatives.map((a) => a.pen.id),
    ).not.toContain('set-a:B1');
  });

  it('finds the globally optimal unique assignment instead of greedy matching', () => {
    const optimalSet: PenSet = {
      id: 'opt',
      name: 'Opt Set',
      pens: [
        makePen('opt', 'A', [50, 0, 0]),
        makePen('opt', 'B', [54, 0, 0]),
        makePen('opt', 'C', [95, 0, 0]),
      ],
    };
    const swatches = [
      makeSwatch('1', [51, 0, 0]), // greedy picks A (d=1), leaving 2 with B (d=6) -> total 7
      makeSwatch('2', [48, 0, 0]), // optimal picks A (d=2) and 1 picks B (d=3) -> total 5
    ];

    const results = matchMotif(swatches, {
      penSets: [optimalSet],
      activeSetIds: ['opt'],
    });

    expect(results[0].pen?.id).toBe('opt:B');
    expect(results[1].pen?.id).toBe('opt:A');
    expect(results[0].isDuplicate).toBe(false);
    expect(results[1].isDuplicate).toBe(false);
  });

  it('excludes pens assigned to other swatches from alternatives while keeping the swatch own pen', () => {
    const swatches = [
      makeSwatch('1', [50, 40, 20]),
      makeSwatch('2', [50.02, 40, 20]),
    ];

    const results = matchMotif(swatches, {
      penSets: [setA],
      activeSetIds: ['set-a'],
    });

    const pen0 = results[0].pen!.id;
    const pen1 = results[1].pen!.id;
    expect(pen0).not.toBe(pen1);

    const alts0 = results[0].alternatives.map((a) => a.pen.id);
    const alts1 = results[1].alternatives.map((a) => a.pen.id);
    expect(alts0).toContain(pen0);
    expect(alts0).not.toContain(pen1);
    expect(alts1).toContain(pen1);
    expect(alts1).not.toContain(pen0);
  });

  it('leaves excess swatches unmatched when fewer active pens than swatches exist', () => {
    const tinySet: PenSet = {
      id: 'tiny',
      name: 'Tiny Set',
      pens: [makePen('tiny', 'P 1', [50, 0, 0]), makePen('tiny', 'P 2', [80, 0, 0])],
    };
    const swatches = [
      makeSwatch('1', [50, 0, 0]),
      makeSwatch('2', [60, 0, 0]),
      makeSwatch('3', [80, 0, 0]),
      makeSwatch('4', [10, 0, 0]),
    ];

    const results = matchMotif(swatches, {
      penSets: [tinySet],
      activeSetIds: ['tiny'],
    });

    const matched = results.filter((r) => r.pen !== null);
    const unmatched = results.filter((r) => r.pen === null);
    expect(matched).toHaveLength(2);
    expect(unmatched).toHaveLength(2);
    expect(new Set(matched.map((r) => r.pen?.id)).size).toBe(2);
    expect(results.find((r) => r.swatch.label === '1')?.pen?.id).toBe('tiny:P1');
    expect(results.find((r) => r.swatch.label === '3')?.pen?.id).toBe('tiny:P2');
  });

  it('filters out disabled pens and excluded tags (metallic, neon)', () => {
    const swatches = [
      makeSwatch('1', [42, -15, -24]), // exact match for M 01 (metallic)
      makeSwatch('2', [66, 48, -5]), // exact match for FP 04 (neon)
      makeSwatch('3', [50, 40, 20]), // exact match for R 1 (disabled)
    ];

    const results = matchMotif(swatches, {
      penSets: [setA],
      activeSetIds: ['set-a'],
      disabledPens: ['set-a:R1'],
      excludedTags: ['metallic', 'neon'],
    });

    expect(results[0].pen?.id).not.toBe('set-a:M01');
    expect(results[1].pen?.id).not.toBe('set-a:FP04');
    expect(results[2].pen?.id).toBe('set-a:R2');

    const allAltIds = results.flatMap((r) => r.alternatives.map((a) => a.pen.id));
    expect(allAltIds).not.toContain('set-a:M01');
    expect(allAltIds).not.toContain('set-a:FP04');
    expect(allAltIds).not.toContain('set-a:R1');
  });

  it('gives manual override precedence and marks unavailable overrides without hiding them', () => {
    const swatches = [
      makeSwatch('a', [50, 40, 20]),
      makeSwatch('b', [30, 5, -40]),
      makeSwatch('c', [55, -35, 25]),
    ];

    const results = matchMotif(swatches, {
      penSets: [setA, setB],
      activeSetIds: ['set-a'], // set-b is inactive!
      disabledPens: ['set-a:R10'],
      excludedTags: ['metallic'],
      overrides: {
        a: 'set-a:R10', // disabled pen
        b: 'set-b:O2', // inactive set
        c: 'set-a:M01', // excluded tag
      },
    });

    expect(results[0].pen?.id).toBe('set-a:R10');
    expect(results[0].isOverride).toBe(true);
    expect(results[0].isOverrideUnavailable).toBe(true);

    expect(results[1].pen?.id).toBe('set-b:O2');
    expect(results[1].penSetName).toBe('Ohuhu 120');
    expect(results[1].isOverride).toBe(true);
    expect(results[1].isOverrideUnavailable).toBe(true);

    expect(results[2].pen?.id).toBe('set-a:M01');
    expect(results[2].isOverride).toBe(true);
    expect(results[2].isOverrideUnavailable).toBe(true);
  });

  it('handles an empty pen pool gracefully', () => {
    const swatches = [makeSwatch('1', [50, 40, 20])];

    const noSets = matchMotif(swatches, {
      penSets: [setA],
      activeSetIds: [],
    });

    expect(noSets).toHaveLength(1);
    expect(noSets[0]).toMatchObject({
      pen: null,
      penSetId: null,
      penSetName: null,
      deltaE: null,
      quality: null,
      alternatives: [],
      isOverride: false,
      isOverrideUnavailable: false,
      usageCount: 0,
      isDuplicate: false,
    });
  });

  it('matches 27 swatches against 450 pens in well under 100 ms', () => {
    const pens: Pen[] = [];
    for (let i = 0; i < 450; i++) {
      pens.push(
        makePen('perf-set', `P ${i + 1}`, [
          (i * 7) % 100,
          ((i * 13) % 160) - 80,
          ((i * 19) % 160) - 80,
        ]),
      );
    }
    const perfSet: PenSet = { id: 'perf-set', name: 'Perf 450', pens };

    const swatches: Swatch[] = [];
    for (let i = 0; i < 27; i++) {
      swatches.push(
        makeSwatch(String(i + 1), [
          (i * 11) % 100,
          ((i * 23) % 120) - 60,
          ((i * 31) % 120) - 60,
        ]),
      );
    }

    // Warmup JIT
    matchMotif(swatches, { penSets: [perfSet], activeSetIds: ['perf-set'] });

    const start = performance.now();
    const results = matchMotif(swatches, {
      penSets: [perfSet],
      activeSetIds: ['perf-set'],
    });
    const elapsedMs = performance.now() - start;

    expect(results).toHaveLength(27);
    expect(new Set(results.map((r) => r.pen?.id)).size).toBe(27);
    expect(elapsedMs).toBeLessThan(100);
  });
});

describe('buildShoppingList & comparePenCodes', () => {
  it('compares pen codes naturally with numeric awareness', () => {
    const codes = ['R 10', 'R 2', 'R 1', 'M 12', 'M 2'];
    const sorted = [...codes].sort(comparePenCodes);
    expect(sorted).toEqual(['M 2', 'M 12', 'R 1', 'R 2', 'R 10']);
  });

  it('groups pens by penSet.name, keeps unique assignments separate, merges explicit duplicate overrides, and sorts naturally', () => {
    const setInfiart: PenSet = {
      id: 'infiart',
      name: 'Infiart 240',
      pens: [
        makePen('infiart', 'R 10', [50, 40, 20]),
        makePen('infiart', 'R 2', [30, 5, -40]),
      ],
    };
    const setOhuhu: PenSet = {
      id: 'ohuhu',
      name: 'Ohuhu 120',
      pens: [makePen('ohuhu', 'B 5', [85, -5, 75])],
    };

    const swatches = [
      makeSwatch('3', [50, 40, 20]),
      makeSwatch('5', [85, -5, 75]),
      makeSwatch('7', [30, 5, -40]),
    ];

    const uniqueMatches = matchMotif(swatches, {
      penSets: [setInfiart, setOhuhu],
      activeSetIds: ['infiart', 'ohuhu'],
    });
    const uniqueGroups = buildShoppingList(uniqueMatches);
    expect(uniqueGroups.map((g) => g.penSetName)).toEqual([
      'Infiart 240',
      'Ohuhu 120',
    ]);
    expect(uniqueGroups[0].items.map((item) => item.pen.code)).toEqual([
      'R 2',
      'R 10',
    ]);
    expect(uniqueGroups[0].items[0].labels).toEqual(['7']);
    expect(uniqueGroups[0].items[1].labels).toEqual(['3']);
    expect(uniqueGroups[1].items.map((item) => item.pen.code)).toEqual(['B 5']);
    expect(uniqueGroups[1].items[0].labels).toEqual(['5']);

    const dupMatches = matchMotif(
      [...swatches, makeSwatch('9', [50.01, 40, 20])],
      {
        penSets: [setInfiart, setOhuhu],
        activeSetIds: ['infiart', 'ohuhu'],
        overrides: {
          '3': 'infiart:R10',
          '9': 'infiart:R10',
        },
      },
    );

    const groups = buildShoppingList(dupMatches);
    expect(groups.map((g) => g.penSetName)).toEqual([
      'Infiart 240',
      'Ohuhu 120',
    ]);
    expect(groups[0].items.map((item) => item.pen.code)).toEqual([
      'R 2',
      'R 10',
    ]);
    expect(groups[0].items[0].labels).toEqual(['7']);
    expect(groups[0].items[1].labels).toEqual(['3', '9']);
    expect(groups[1].items.map((item) => item.pen.code)).toEqual(['B 5']);
    expect(groups[1].items[0].labels).toEqual(['5']);
  });

  it('skips unmatched swatches and preserves unavailable flag on overrides', () => {
    const setInfiart: PenSet = {
      id: 'infiart',
      name: 'Infiart 240',
      pens: [makePen('infiart', 'M 01', [42, -15, -24], ['metallic'])],
    };

    const emptyMatches = matchMotif([makeSwatch('1', [42, -15, -24])], {
      penSets: [setInfiart],
      activeSetIds: [],
    });
    expect(buildShoppingList(emptyMatches)).toEqual([]);

    const overrideMatches = matchMotif([makeSwatch('1', [42, -15, -24])], {
      penSets: [setInfiart],
      activeSetIds: ['infiart'],
      excludedTags: ['metallic'],
      overrides: { '1': 'infiart:M01' },
    });
    const list = buildShoppingList(overrideMatches);
    expect(list).toHaveLength(1);
    expect(list[0].items[0].isUnavailable).toBe(true);
    expect(list[0].items[0].labels).toEqual(['1']);
  });
});

describe('black-only matching for swatch 1', () => {
  const blackSet: PenSet = {
    id: 'black-set',
    name: 'Black Test Set',
    pens: [
      makePen('black-set', 'S 119', [0.47, 1.23, -2.56]), // true black
      makePen('black-set', '611', [7.1, 2.04, -4.01]), // true black
      makePen('black-set', '120', [8.9, -0.57, -3.64]), // true black
      makePen('black-set', 'BG-117', [18.59, 4.39, 2.37]), // dark grey (L* > 15)
      makePen('black-set', 'O 1115', [14.73, 25.34, 20.86]), // dark brown (C* > 8)
      makePen('black-set', 'P 4100', [7.29, 18.13, -34.03]), // deep blue (C* > 8)
      makePen('black-set', 'P 497', [42.3, 0.2, -1.4]), // mid grey
    ],
  };

  it('classifies true black vs dark grey, brown, and deep blue boundaries accurately', () => {
    expect(isBlackLab([0, 0, 0])).toBe(true);
    expect(isBlackLab([15, 0, 8])).toBe(true);
    expect(isBlackLab([15.01, 0, 0])).toBe(false);
    expect(isBlackLab([10, 0, 8.01])).toBe(false);

    expect(isBlackPen(blackSet.pens[0])).toBe(true); // S 119
    expect(isBlackPen(blackSet.pens[1])).toBe(true); // 611
    expect(isBlackPen(blackSet.pens[2])).toBe(true); // 120
    expect(isBlackPen(blackSet.pens[3])).toBe(false); // BG-117
    expect(isBlackPen(blackSet.pens[4])).toBe(false); // O 1115
    expect(isBlackPen(blackSet.pens[5])).toBe(false); // P 4100
    expect(isBlackPen(blackSet.pens[6])).toBe(false); // P 497

    expect(isBlackOnlySwatch(makeSwatch('1', [0, 0, 0]), 0)).toBe(true);
    expect(isBlackOnlySwatch(makeSwatch('1', [0, 0, 0]), 1)).toBe(false);
    expect(isBlackOnlySwatch(makeSwatch('2', [0, 0, 0]), 0)).toBe(false);
    expect(isBlackOnlySwatch(makeSwatch('1', [50, 40, 20]), 0)).toBe(false);
  });

  it('matches swatch 1 only to black pens and excludes greys/browns from alternatives', () => {
    const swatches = [
      makeSwatch('1', [0, 0, 0]),
      makeSwatch('2', [42, 0, -1]),
    ];

    const results = matchMotif(swatches, {
      penSets: [blackSet],
      activeSetIds: ['black-set'],
      topN: 8,
    });

    expect(results[0].pen?.id).toBe('black-set:S119');
    expect(results[0].alternatives.map((a) => a.pen.id).sort()).toEqual([
      'black-set:120',
      'black-set:611',
      'black-set:S119',
    ]);
    expect(results[1].pen?.id).toBe('black-set:P497');
  });

  it('leaves swatch 1 unmatched with empty alternatives when no black pens are available', () => {
    const swatches = [
      makeSwatch('1', [0, 0, 0]),
      makeSwatch('2', [42, 0, -1]),
    ];

    const results = matchMotif(swatches, {
      penSets: [blackSet],
      activeSetIds: ['black-set'],
      disabledPens: ['black-set:S119', 'black-set:611', 'black-set:120'],
    });

    expect(results[0].pen).toBeNull();
    expect(results[0].alternatives).toEqual([]);
    expect(results[1].pen?.id).toBe('black-set:P497');
  });

  it('reserves black pens for swatch 1 so dark non-black swatches do not steal them', () => {
    const swatches = [
      makeSwatch('1', [0, 0, 0]),
      makeSwatch('2', [10, 0, 0]), // very dark, would otherwise grab a black pen
    ];

    const results = matchMotif(swatches, {
      penSets: [blackSet],
      activeSetIds: ['black-set'],
    });

    expect(results[0].pen?.id).toBe('black-set:S119');
    expect(isBlackPen(results[1].pen!)).toBe(false);
    expect(results[0].alternatives.map((a) => a.pen.id).sort()).toEqual([
      'black-set:120',
      'black-set:611',
      'black-set:S119',
    ]);
    expect(
      results[1].alternatives.some((a) => isBlackPen(a.pen)),
    ).toBe(false);
  });

  it('verifies all real books and pen sets in public/data enforce black-only matching for color 1', () => {
    const dataDir = resolve(process.cwd(), 'public/data');
    const manifest = JSON.parse(
      readFileSync(resolve(dataDir, 'manifest.json'), 'utf-8'),
    ) as Manifest;
    const penSets = manifest.penSets.map(
      (meta) =>
        JSON.parse(
          readFileSync(resolve(dataDir, meta.file), 'utf-8'),
        ) as PenSet,
    );
    const books = manifest.books.map(
      (meta) =>
        JSON.parse(readFileSync(resolve(dataDir, meta.file), 'utf-8')) as Book,
    );

    const expectedBlackIds = new Set([
      'infiart-240:S119',
      'guangna-288:611',
      'ohuhu-120:120',
    ]);
    const allSetIds = manifest.penSets.map((s) => s.id);

    for (const book of books) {
      for (const motif of book.motifs) {
        expect(motif.swatches[0].label).toBe('1');
        expect(motif.swatches[0].hex).toBe('#000000');
        expect(motif.swatches[0].lab).toEqual([0, 0, 0]);

        const matches = matchMotif(motif.swatches, {
          penSets,
          activeSetIds: allSetIds,
        });
        expect(matches[0].pen).not.toBeNull();
        expect(isBlackPen(matches[0].pen!)).toBe(true);
        expect(expectedBlackIds.has(matches[0].pen!.id)).toBe(true);
        expect(
          matches[0].alternatives.every((a) => expectedBlackIds.has(a.pen.id)),
        ).toBe(true);
      }
    }

    // With only sets lacking true black pens (languo-90, funnastic-24), swatch 1 must stay unmatched
    const firstMotif = books[0].motifs[0];
    const noBlackMatches = matchMotif(firstMotif.swatches, {
      penSets,
      activeSetIds: ['languo-90', 'funnastic-24'],
    });
    expect(noBlackMatches[0].pen).toBeNull();
    expect(noBlackMatches[0].alternatives).toEqual([]);
  });
});
