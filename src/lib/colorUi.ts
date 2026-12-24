import type { LabTuple, MatchQuality, Motif } from './types';

export type MotifStatus = 'open' | 'in-progress' | 'done';

export interface QualityMeta {
  label: string;
  badgeClass: string;
  dotClass: string;
}

const QUALITY_META: Record<MatchQuality, QualityMeta> = {
  excellent: {
    label: 'Sehr gut',
    badgeClass: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    dotClass: 'bg-emerald-500',
  },
  good: {
    label: 'Gut',
    badgeClass: 'bg-teal-50 text-teal-800 border-teal-200',
    dotClass: 'bg-teal-500',
  },
  fair: {
    label: 'Akzeptabel',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    dotClass: 'bg-amber-500',
  },
  poor: {
    label: 'Grob',
    badgeClass: 'bg-rose-50 text-rose-800 border-rose-200',
    dotClass: 'bg-rose-500',
  },
};

/**
 * Chooses a high-contrast foreground text color based on CIELAB lightness L*.
 */
export function getContrastTextColor(lab: LabTuple): '#ffffff' | '#111827' {
  return lab[0] >= 58 ? '#111827' : '#ffffff';
}

/**
 * Returns German label and neutral-friendly badge styles for a ΔE₀₀ quality tier.
 */
export function getQualityMeta(quality: MatchQuality): QualityMeta {
  return QUALITY_META[quality];
}

/**
 * Formats a ΔE₀₀ distance concisely for mobile UI badges.
 */
export function formatDeltaE(deltaE: number): string {
  return `ΔE ${deltaE.toFixed(1)}`;
}

/**
 * Formats a motif number or double-page spread range (e.g. "1" or "1–2").
 */
export function formatMotifNumber(
  motif: Pick<Motif, 'number' | 'endNumber'>,
): string {
  return motif.endNumber !== undefined
    ? `${motif.number}–${motif.endNumber}`
    : String(motif.number);
}

/**
 * Classifies motif completion status from total swatch count and checked count.
 */
export function getMotifStatus(
  swatchCount: number,
  checkedCount: number,
): MotifStatus {
  if (checkedCount <= 0) {
    return 'open';
  }
  if (swatchCount > 0 && checkedCount >= swatchCount) {
    return 'done';
  }
  return 'in-progress';
}
