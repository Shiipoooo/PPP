export type LabTuple = [number, number, number];

export interface PenSetMeta {
  id: string;
  name: string;
  count: number;
  file: string;
}

export interface BookMeta {
  id: string;
  title: string;
  motifCount: number;
  file: string;
}

export interface Manifest {
  version: number;
  penSets: PenSetMeta[];
  books: BookMeta[];
}

export interface Pen {
  id: string;
  code: string;
  hex: string;
  lab: LabTuple;
  tags: string[];
}

export interface PenSet {
  id: string;
  name: string;
  pens: Pen[];
}

export interface Swatch {
  label: string;
  hex: string;
  lab: LabTuple;
}

export interface Motif {
  number: number;
  endNumber?: number;
  swatches: Swatch[];
}

export interface Book {
  id: string;
  title: string;
  motifs: Motif[];
}

export interface UserSettings {
  activeSetIds: string[];
  excludedTags: string[];
  knownSetIds?: string[];
}

export interface MotifProgress {
  bookId: string;
  motifNumber: number;
  checkedLabels: string[];
  overrides: Record<string, string>;
  updatedAt: number;
}

export type MatchQuality = 'excellent' | 'good' | 'fair' | 'poor';

export interface DeltaEClassification {
  quality: MatchQuality;
  label: string;
}

export interface PenCandidate {
  pen: Pen;
  penSetId: string;
  penSetName: string;
  deltaE: number;
  quality: MatchQuality;
}

export interface SwatchMatch {
  swatch: Swatch;
  pen: Pen | null;
  penSetId: string | null;
  penSetName: string | null;
  deltaE: number | null;
  quality: MatchQuality | null;
  alternatives: PenCandidate[];
  isOverride: boolean;
  isOverrideUnavailable: boolean;
  usageCount: number;
  isDuplicate: boolean;
}

export interface ShoppingListItem {
  pen: Pen;
  penSetId: string;
  penSetName: string;
  labels: string[];
  isUnavailable: boolean;
}

export interface ShoppingListGroup {
  penSetId: string;
  penSetName: string;
  items: ShoppingListItem[];
}
