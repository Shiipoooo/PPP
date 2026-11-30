import { ciede2000, classifyDeltaE } from './ciede2000';
import type {
  Pen,
  PenCandidate,
  PenSet,
  ShoppingListGroup,
  ShoppingListItem,
  Swatch,
  SwatchMatch,
} from './types';

export const DEFAULT_TOP_ALTERNATIVES = 8;

export interface MatchMotifOptions {
  penSets: PenSet[];
  activeSetIds: string[];
  disabledPens?: Iterable<string>;
  excludedTags?: Iterable<string>;
  overrides?: Record<string, string>;
  topN?: number;
}

interface PoolEntry {
  pen: Pen;
  penSetId: string;
  penSetName: string;
}

interface ScoredPoolEntry {
  entry: PoolEntry;
  deltaE: number;
}

/**
 * Matches every swatch of a motif independently against the filtered pen pool
 * using CIEDE2000, applying manual overrides and annotating duplicate pen usage.
 */
export function matchMotif(
  swatches: Swatch[],
  options: MatchMotifOptions,
): SwatchMatch[] {
  const {
    penSets,
    activeSetIds,
    disabledPens = [],
    excludedTags = [],
    overrides = {},
    topN = DEFAULT_TOP_ALTERNATIVES,
  } = options;

  const activeSetIdSet = new Set(activeSetIds);
  const disabledPenSet = new Set(disabledPens);
  const excludedTagSet = new Set(excludedTags);
  const clampedTopN = Math.max(0, Math.floor(topN));

  const allPensById = new Map<string, PoolEntry>();
  const availablePool: PoolEntry[] = [];
  const availablePenIds = new Set<string>();

  for (const penSet of penSets) {
    const isSetActive = activeSetIdSet.has(penSet.id);
    for (const pen of penSet.pens) {
      const entry: PoolEntry = {
        pen,
        penSetId: penSet.id,
        penSetName: penSet.name,
      };
      allPensById.set(pen.id, entry);

      if (!isSetActive || disabledPenSet.has(pen.id)) {
        continue;
      }

      let hasExcludedTag = false;
      for (const tag of pen.tags) {
        if (excludedTagSet.has(tag)) {
          hasExcludedTag = true;
          break;
        }
      }
      if (hasExcludedTag) {
        continue;
      }

      availablePool.push(entry);
      availablePenIds.add(pen.id);
    }
  }

  const poolLen = availablePool.length;
  const scoredBuffer: ScoredPoolEntry[] = new Array(poolLen);

  const preliminaryResults: SwatchMatch[] = swatches.map((swatch) => {
    for (let i = 0; i < poolLen; i++) {
      const entry = availablePool[i];
      scoredBuffer[i] = {
        entry,
        deltaE: ciede2000(swatch.lab, entry.pen.lab),
      };
    }

    scoredBuffer.sort(
      (a, b) =>
        a.deltaE - b.deltaE || a.entry.pen.id.localeCompare(b.entry.pen.id),
    );

    const altCount = Math.min(clampedTopN, poolLen);
    const alternatives: PenCandidate[] = new Array(altCount);
    for (let i = 0; i < altCount; i++) {
      const scored = scoredBuffer[i];
      alternatives[i] = {
        pen: scored.entry.pen,
        penSetId: scored.entry.penSetId,
        penSetName: scored.entry.penSetName,
        deltaE: scored.deltaE,
        quality: classifyDeltaE(scored.deltaE).quality,
      };
    }

    const overridePenId = overrides[swatch.label];
    const overrideEntry =
      overridePenId !== undefined ? allPensById.get(overridePenId) : undefined;

    if (overrideEntry !== undefined) {
      const deltaE = ciede2000(swatch.lab, overrideEntry.pen.lab);
      return {
        swatch,
        pen: overrideEntry.pen,
        penSetId: overrideEntry.penSetId,
        penSetName: overrideEntry.penSetName,
        deltaE,
        quality: classifyDeltaE(deltaE).quality,
        alternatives,
        isOverride: true,
        isOverrideUnavailable: !availablePenIds.has(overrideEntry.pen.id),
        usageCount: 0,
        isDuplicate: false,
      };
    }

    if (poolLen > 0) {
      const best = scoredBuffer[0];
      const quality =
        alternatives[0]?.quality ?? classifyDeltaE(best.deltaE).quality;
      return {
        swatch,
        pen: best.entry.pen,
        penSetId: best.entry.penSetId,
        penSetName: best.entry.penSetName,
        deltaE: best.deltaE,
        quality,
        alternatives,
        isOverride: false,
        isOverrideUnavailable: false,
        usageCount: 0,
        isDuplicate: false,
      };
    }

    return {
      swatch,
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
    };
  });

  const usageCounts = new Map<string, number>();
  for (const match of preliminaryResults) {
    if (match.pen !== null) {
      usageCounts.set(match.pen.id, (usageCounts.get(match.pen.id) ?? 0) + 1);
    }
  }

  for (const match of preliminaryResults) {
    if (match.pen !== null) {
      const count = usageCounts.get(match.pen.id) ?? 0;
      match.usageCount = count;
      match.isDuplicate = count > 1;
    }
  }

  return preliminaryResults;
}

/**
 * Compares pen codes using natural numeric-aware ordering (e.g. "M 2" < "M 10").
 */
export function comparePenCodes(a: string, b: string): number {
  const numericOrder = a.localeCompare(b, undefined, {
    numeric: true,
    sensitivity: 'base',
  });
  if (numericOrder !== 0) {
    return numericOrder;
  }
  return a.localeCompare(b);
}

/**
 * Groups all actively assigned pens of a motif by pen set name, merges duplicate
 * pen entries with all corresponding swatch labels, and sorts naturally by pen code.
 */
export function buildShoppingList(matches: SwatchMatch[]): ShoppingListGroup[] {
  const groupMap = new Map<
    string,
    {
      penSetId: string;
      penSetName: string;
      itemsByPenId: Map<string, ShoppingListItem>;
    }
  >();

  for (const match of matches) {
    if (
      match.pen === null ||
      match.penSetId === null ||
      match.penSetName === null
    ) {
      continue;
    }

    let group = groupMap.get(match.penSetId);
    if (!group) {
      group = {
        penSetId: match.penSetId,
        penSetName: match.penSetName,
        itemsByPenId: new Map(),
      };
      groupMap.set(match.penSetId, group);
    }

    const existingItem = group.itemsByPenId.get(match.pen.id);
    if (existingItem) {
      if (!existingItem.labels.includes(match.swatch.label)) {
        existingItem.labels.push(match.swatch.label);
      }
      if (match.isOverrideUnavailable) {
        existingItem.isUnavailable = true;
      }
    } else {
      group.itemsByPenId.set(match.pen.id, {
        pen: match.pen,
        penSetId: match.penSetId,
        penSetName: match.penSetName,
        labels: [match.swatch.label],
        isUnavailable: match.isOverrideUnavailable,
      });
    }
  }

  const groups: ShoppingListGroup[] = [];
  for (const group of groupMap.values()) {
    const items = Array.from(group.itemsByPenId.values()).sort((a, b) =>
      comparePenCodes(a.pen.code, b.pen.code),
    );
    groups.push({
      penSetId: group.penSetId,
      penSetName: group.penSetName,
      items,
    });
  }

  groups.sort((a, b) =>
    a.penSetName.localeCompare(b.penSetName, 'de', { sensitivity: 'base' }),
  );

  return groups;
}
