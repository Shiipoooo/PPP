import { describe, expect, it } from 'vitest';
import { ciede2000, classifyDeltaE } from '../ciede2000';
import type { LabTuple } from '../types';

interface SharmaPair {
  name: string;
  lab1: LabTuple;
  lab2: LabTuple;
  expected: number;
}

/**
 * Reference test vectors from Sharma, Wu, Dalal (2005):
 * "The CIEDE2000 Color-Difference Formula: Implementation Notes,
 * Supplementary Test Data, and Mathematical Observations", Table 1.
 */
const SHARMA_2005_PAIRS: SharmaPair[] = [
  {
    name: 'Pair 1 (blue region)',
    lab1: [50.0, 2.6772, -79.7751],
    lab2: [50.0, 0.0, -82.7485],
    expected: 2.0425,
  },
  {
    name: 'Pair 2 (blue region)',
    lab1: [50.0, 3.1571, -77.2803],
    lab2: [50.0, 0.0, -82.7485],
    expected: 2.8615,
  },
  {
    name: 'Pair 3 (blue region)',
    lab1: [50.0, 2.8361, -74.02],
    lab2: [50.0, 0.0, -82.7485],
    expected: 3.4412,
  },
  {
    name: 'Pair 4 (blue region, unit ΔE)',
    lab1: [50.0, -1.3802, -84.2814],
    lab2: [50.0, 0.0, -82.7485],
    expected: 1.0,
  },
  {
    name: 'Pair 5 (blue region, unit ΔE)',
    lab1: [50.0, -1.1848, -84.8006],
    lab2: [50.0, 0.0, -82.7485],
    expected: 1.0,
  },
  {
    name: 'Pair 6 (blue region, unit ΔE)',
    lab1: [50.0, -0.9009, -85.5211],
    lab2: [50.0, 0.0, -82.7485],
    expected: 1.0,
  },
  {
    name: "Pair 7 (achromatic C'1 = 0)",
    lab1: [50.0, 0.0, 0.0],
    lab2: [50.0, -1.0, 2.0],
    expected: 2.3669,
  },
  {
    name: "Pair 8 (achromatic C'2 = 0)",
    lab1: [50.0, -1.0, 2.0],
    lab2: [50.0, 0.0, 0.0],
    expected: 2.3669,
  },
  {
    name: 'Pair 9 (180° hue boundary, just below 180°)',
    lab1: [50.0, 2.49, -0.001],
    lab2: [50.0, -2.49, 0.0009],
    expected: 7.1792,
  },
  {
    name: 'Pair 10 (180° hue boundary, exact)',
    lab1: [50.0, 2.49, -0.001],
    lab2: [50.0, -2.49, 0.001],
    expected: 7.1792,
  },
  {
    name: 'Pair 11 (180° hue boundary, just above 180°)',
    lab1: [50.0, 2.49, -0.001],
    lab2: [50.0, -2.49, 0.0011],
    expected: 7.2195,
  },
  {
    name: 'Pair 12 (180° hue boundary reversed)',
    lab1: [50.0, -2.49, 0.0009],
    lab2: [50.0, 2.49, -0.001],
    expected: 7.1792,
  },
  {
    name: 'Pair 13 (180° hue boundary reversed exact)',
    lab1: [50.0, -2.49, 0.001],
    lab2: [50.0, 2.49, -0.001],
    expected: 7.1792,
  },
  {
    name: 'Pair 14 (180° hue boundary reversed above)',
    lab1: [50.0, -2.49, 0.0011],
    lab2: [50.0, 2.49, -0.001],
    expected: 7.2195,
  },
  {
    name: 'Pair 16 (hue wraparound 0° vs 270°)',
    lab1: [50.0, 2.5, 0.0],
    lab2: [50.0, 0.0, -2.5],
    expected: 4.3065,
  },
  {
    name: 'Pair 17 (hue wraparound near 0°/360°)',
    lab1: [50.0, 2.5, 0.0],
    lab2: [73.0, 25.0, -18.0],
    expected: 27.1492,
  },
  {
    name: 'Pair 21 (unit ΔE near positive a-axis)',
    lab1: [50.0, 2.5, 0.0],
    lab2: [50.0, 3.1736, 0.5854],
    expected: 1.0,
  },
  {
    name: 'Pair 25 (green-yellow high chroma)',
    lab1: [60.2574, -34.0099, 36.2677],
    lab2: [60.4626, -34.1751, 39.4387],
    expected: 1.2644,
  },
];

describe('ciede2000', () => {
  it.each(SHARMA_2005_PAIRS)(
    'matches Sharma, Wu, Dalal (2005) $name within 0.0001',
    ({ lab1, lab2, expected }) => {
      const actual = ciede2000(lab1, lab2);
      expect(Math.abs(actual - expected)).toBeLessThan(0.0001);
    },
  );

  it('returns 0 for identical Lab colors including achromatic neutrals', () => {
    expect(ciede2000([0, 0, 0], [0, 0, 0])).toBe(0);
    expect(ciede2000([100, 0, 0], [100, 0, 0])).toBe(0);
    expect(ciede2000([50, 0, 0], [50, 0, 0])).toBe(0);
    expect(ciede2000([42.1, -14.8, -24.3], [42.1, -14.8, -24.3])).toBe(0);
  });

  it('is symmetric for arbitrary Lab pairs including hue wraparound', () => {
    const pairs: [LabTuple, LabTuple][] = [
      [
        [50.0, 2.5, 0.0001],
        [50.0, 2.5, -0.0001],
      ],
      [
        [29.4, 48.2, 6.1],
        [66.12, 47.96, -5.45],
      ],
      [
        [0.0, 0.0, 0.0],
        [50.0, 0.0, 0.0],
      ],
    ];

    for (const [a, b] of pairs) {
      expect(Math.abs(ciede2000(a, b) - ciede2000(b, a))).toBeLessThan(1e-12);
    }
  });
});

describe('classifyDeltaE', () => {
  it('classifies deltaE thresholds with German labels', () => {
    expect(classifyDeltaE(0)).toEqual({
      quality: 'excellent',
      label: 'Sehr gut',
    });
    expect(classifyDeltaE(2.0)).toEqual({
      quality: 'excellent',
      label: 'Sehr gut',
    });
    expect(classifyDeltaE(2.0001)).toEqual({
      quality: 'good',
      label: 'Gut',
    });
    expect(classifyDeltaE(5.0)).toEqual({
      quality: 'good',
      label: 'Gut',
    });
    expect(classifyDeltaE(5.0001)).toEqual({
      quality: 'fair',
      label: 'Akzeptabel',
    });
    expect(classifyDeltaE(10.0)).toEqual({
      quality: 'fair',
      label: 'Akzeptabel',
    });
    expect(classifyDeltaE(10.0001)).toEqual({
      quality: 'poor',
      label: 'Grob',
    });
  });
});
