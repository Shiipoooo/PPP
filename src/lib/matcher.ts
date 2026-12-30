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
export const BLACK_MAX_L = 15;
export const BLACK_MAX_CHROMA = 8;

export function isBlackLab(lab: readonly [number, number, number]): boolean {
  return lab[0] <= BLACK_MAX_L && Math.hypot(lab[1], lab[2]) <= BLACK_MAX_CHROMA;
}

export function isBlackPen(pen: Pen): boolean {
  return isBlackLab(pen.lab);
}

export function isBlackOnlySwatch(swatch: Swatch, index: number): boolean {
  return index === 0 && swatch.label === '1' && isBlackLab(swatch.lab);
}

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
 * Solves the rectangular minimum-cost linear assignment problem using the
 * Hungarian algorithm. Returns an Int32Array of length `rows` mapping each row
 * to its assigned column index, or -1 if left unassigned (when rows > cols).
 */
export function solveMinCostAssignment(
  costs: Float64Array,
  rows: number,
  cols: number,
): Int32Array {
  const result = new Int32Array(rows).fill(-1);
  if (rows === 0 || cols === 0) {
    return result;
  }

  const transposed = rows > cols;
  const n = transposed ? cols : rows;
  const m = transposed ? rows : cols;

  const u = new Float64Array(n + 1);
  const v = new Float64Array(m + 1);
  const p = new Int32Array(m + 1);
  const way = new Int32Array(m + 1);
  const minv = new Float64Array(m + 1);
  const used = new Uint8Array(m + 1);

  for (let i = 1; i <= n; i++) {
    p[0] = i;
    let j0 = 0;
    minv.fill(Infinity);
    used.fill(0);

    do {
      used[j0] = 1;
      const i0 = p[j0];
      let delta = Infinity;
      let j1 = 0;

      for (let j = 1; j <= m; j++) {
        if (used[j] === 0) {
          const cost = transposed
            ? costs[(j - 1) * cols + (i0 - 1)]
            : costs[(i0 - 1) * cols + (j - 1)];
          const cur = cost - u[i0] - v[j];
          if (cur < minv[j]) {
            minv[j] = cur;
            way[j] = j0;
          }
          if (minv[j] < delta) {
            delta = minv[j];
            j1 = j;
          }
        }
      }

      for (let j = 0; j <= m; j++) {
        if (used[j] !== 0) {
          u[p[j]] += delta;
          v[j] -= delta;
        } else {
          minv[j] -= delta;
        }
      }

      j0 = j1;
    } while (p[j0] !== 0);

    do {
      const j1 = way[j0];
      p[j0] = p[j1];
      j0 = j1;
    } while (j0 !== 0);
  }

  for (let j = 1; j <= m; j++) {
    if (p[j] > 0) {
      if (transposed) {
        result[j - 1] = p[j] - 1;
      } else {
        result[p[j] - 1] = j - 1;
      }
    }
  }

  return result;
}

/**
 * Matches every swatch of a motif against the filtered pen pool using CIEDE2000
 * with globally optimal 1-to-1 unique pen assignment per motif (no pen is
 * automatically reused across two tiles on the same page), while honoring
 * manual overrides and excluding pens assigned to other tiles from alternatives.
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

  availablePool.sort((a, b) => a.pen.id.localeCompare(b.pen.id));

  const swatchCount = swatches.length;
  const poolLen = availablePool.length;

  const isBlackSwatchFlags = swatches.map((swatch, idx) =>
    isBlackOnlySwatch(swatch, idx),
  );
  const hasBlackOnlySwatch = isBlackSwatchFlags.some(Boolean);

  const overrideEntries: Array<PoolEntry | undefined> = new Array(swatchCount);
  const reservedPenIds = new Set<string>();
  const blackAutoIndices: number[] = [];
  const regularAutoIndices: number[] = [];

  for (let sIdx = 0; sIdx < swatchCount; sIdx++) {
    const overridePenId = overrides[swatches[sIdx].label];
    const overrideEntry =
      overridePenId !== undefined ? allPensById.get(overridePenId) : undefined;
    if (overrideEntry !== undefined) {
      overrideEntries[sIdx] = overrideEntry;
      reservedPenIds.add(overrideEntry.pen.id);
    } else if (isBlackSwatchFlags[sIdx]) {
      blackAutoIndices.push(sIdx);
    } else {
      regularAutoIndices.push(sIdx);
    }
  }

  const allCosts = new Float64Array(swatchCount * poolLen);
  for (let sIdx = 0; sIdx < swatchCount; sIdx++) {
    const swatchLab = swatches[sIdx].lab;
    const rowOffset = sIdx * poolLen;
    for (let pIdx = 0; pIdx < poolLen; pIdx++) {
      allCosts[rowOffset + pIdx] = ciede2000(
        swatchLab,
        availablePool[pIdx].pen.lab,
      );
    }
  }

  const assignedEntries: Array<{
    entry: PoolEntry;
    deltaE: number;
    isOverride: boolean;
    isOverrideUnavailable: boolean;
  } | null> = new Array(swatchCount).fill(null);

  for (let sIdx = 0; sIdx < swatchCount; sIdx++) {
    const overrideEntry = overrideEntries[sIdx];
    if (overrideEntry !== undefined) {
      const deltaE = ciede2000(swatches[sIdx].lab, overrideEntry.pen.lab);
      assignedEntries[sIdx] = {
        entry: overrideEntry,
        deltaE,
        isOverride: true,
        isOverrideUnavailable: !availablePenIds.has(overrideEntry.pen.id),
      };
    }
  }

  // Stage 1: match black-only auto swatches strictly against free black pens
  if (blackAutoIndices.length > 0) {
    const freeBlackPoolIndices: number[] = [];
    for (let pIdx = 0; pIdx < poolLen; pIdx++) {
      const entry = availablePool[pIdx];
      if (!reservedPenIds.has(entry.pen.id) && isBlackPen(entry.pen)) {
        freeBlackPoolIndices.push(pIdx);
      }
    }

    const blackCount = blackAutoIndices.length;
    const freeBlackCount = freeBlackPoolIndices.length;
    const blackCosts = new Float64Array(blackCount * freeBlackCount);
    for (let bIdx = 0; bIdx < blackCount; bIdx++) {
      const rowOffset = blackAutoIndices[bIdx] * poolLen;
      const blackRowOffset = bIdx * freeBlackCount;
      for (let fIdx = 0; fIdx < freeBlackCount; fIdx++) {
        blackCosts[blackRowOffset + fIdx] =
          allCosts[rowOffset + freeBlackPoolIndices[fIdx]];
      }
    }

    const blackAssignment = solveMinCostAssignment(
      blackCosts,
      blackCount,
      freeBlackCount,
    );
    for (let bIdx = 0; bIdx < blackCount; bIdx++) {
      const col = blackAssignment[bIdx];
      if (col !== -1) {
        const sIdx = blackAutoIndices[bIdx];
        const pIdx = freeBlackPoolIndices[col];
        const entry = availablePool[pIdx];
        reservedPenIds.add(entry.pen.id);
        assignedEntries[sIdx] = {
          entry,
          deltaE: blackCosts[bIdx * freeBlackCount + col],
          isOverride: false,
          isOverrideUnavailable: false,
        };
      }
    }
  }

  // Stage 2: match regular auto swatches, reserving black pens when swatch '1' is present
  if (regularAutoIndices.length > 0) {
    const freeRegularPoolIndices: number[] = [];
    for (let pIdx = 0; pIdx < poolLen; pIdx++) {
      const entry = availablePool[pIdx];
      if (reservedPenIds.has(entry.pen.id)) {
        continue;
      }
      if (hasBlackOnlySwatch && isBlackPen(entry.pen)) {
        continue;
      }
      freeRegularPoolIndices.push(pIdx);
    }

    const regularCount = regularAutoIndices.length;
    const freeRegularCount = freeRegularPoolIndices.length;
    const regularCosts = new Float64Array(regularCount * freeRegularCount);
    for (let rIdx = 0; rIdx < regularCount; rIdx++) {
      const rowOffset = regularAutoIndices[rIdx] * poolLen;
      const regularRowOffset = rIdx * freeRegularCount;
      for (let fIdx = 0; fIdx < freeRegularCount; fIdx++) {
        regularCosts[regularRowOffset + fIdx] =
          allCosts[rowOffset + freeRegularPoolIndices[fIdx]];
      }
    }

    const regularAssignment = solveMinCostAssignment(
      regularCosts,
      regularCount,
      freeRegularCount,
    );
    for (let rIdx = 0; rIdx < regularCount; rIdx++) {
      const col = regularAssignment[rIdx];
      if (col !== -1) {
        const sIdx = regularAutoIndices[rIdx];
        const pIdx = freeRegularPoolIndices[col];
        assignedEntries[sIdx] = {
          entry: availablePool[pIdx],
          deltaE: regularCosts[rIdx * freeRegularCount + col],
          isOverride: false,
          isOverrideUnavailable: false,
        };
      }
    }
  }

  const usageCounts = new Map<string, number>();
  for (const assigned of assignedEntries) {
    if (assigned !== null) {
      const penId = assigned.entry.pen.id;
      usageCounts.set(penId, (usageCounts.get(penId) ?? 0) + 1);
    }
  }

  const scoredBuffer: ScoredPoolEntry[] = [];
  const results: SwatchMatch[] = new Array(swatchCount);

  for (let sIdx = 0; sIdx < swatchCount; sIdx++) {
    const swatch = swatches[sIdx];
    const assigned = assignedEntries[sIdx];
    const assignedPenId = assigned?.entry.pen.id ?? null;
    const rowOffset = sIdx * poolLen;
    const requireBlack = isBlackSwatchFlags[sIdx];

    scoredBuffer.length = 0;
    for (let pIdx = 0; pIdx < poolLen; pIdx++) {
      const entry = availablePool[pIdx];
      const penId = entry.pen.id;
      if (requireBlack && !isBlackPen(entry.pen)) {
        continue;
      }
      if (
        !requireBlack &&
        hasBlackOnlySwatch &&
        isBlackPen(entry.pen) &&
        assignedPenId !== penId
      ) {
        continue;
      }
      const usedCount = usageCounts.get(penId) ?? 0;
      const maxAllowed = assignedPenId === penId ? 1 : 0;
      if (usedCount <= maxAllowed) {
        scoredBuffer.push({
          entry,
          deltaE: allCosts[rowOffset + pIdx],
        });
      }
    }

    scoredBuffer.sort(
      (a, b) =>
        a.deltaE - b.deltaE || a.entry.pen.id.localeCompare(b.entry.pen.id),
    );

    const altCount = Math.min(clampedTopN, scoredBuffer.length);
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

    if (assigned !== null) {
      const count = usageCounts.get(assigned.entry.pen.id) ?? 0;
      results[sIdx] = {
        swatch,
        pen: assigned.entry.pen,
        penSetId: assigned.entry.penSetId,
        penSetName: assigned.entry.penSetName,
        deltaE: assigned.deltaE,
        quality: classifyDeltaE(assigned.deltaE).quality,
        alternatives,
        isOverride: assigned.isOverride,
        isOverrideUnavailable: assigned.isOverrideUnavailable,
        usageCount: count,
        isDuplicate: count > 1,
      };
    } else {
      results[sIdx] = {
        swatch,
        pen: null,
        penSetId: null,
        penSetName: null,
        deltaE: null,
        quality: null,
        alternatives,
        isOverride: false,
        isOverrideUnavailable: false,
        usageCount: 0,
        isDuplicate: false,
      };
    }
  }

  return results;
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
