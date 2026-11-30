import type { DeltaEClassification } from './types';

const POW_25_7 = 6103515625; // 25^7
const RAD_TO_DEG = 180 / Math.PI;
const DEG_TO_RAD = Math.PI / 180;

function computeHuePrime(aPrime: number, b: number): number {
  if (aPrime === 0 && b === 0) {
    return 0;
  }
  let hue = (Math.atan2(b, aPrime) * RAD_TO_DEG) % 360;
  if (hue < 0) {
    hue += 360;
  }
  if (hue >= 360) {
    hue -= 360;
  }
  return hue;
}

/**
 * Computes the CIEDE2000 perceptual color difference (ΔE₀₀) between two CIELAB tuples
 * using parametric factors kL = kC = kH = 1 (Sharma, Wu, Dalal 2005).
 */
export function ciede2000(
  lab1: readonly [number, number, number],
  lab2: readonly [number, number, number],
): number {
  const [L1, a1, b1] = lab1;
  const [L2, a2, b2] = lab2;

  const C1 = Math.hypot(a1, b1);
  const C2 = Math.hypot(a2, b2);
  const Cbar = (C1 + C2) * 0.5;
  const Cbar2 = Cbar * Cbar;
  const Cbar7 = Cbar2 * Cbar2 * Cbar2 * Cbar;

  const G = 0.5 * (1 - Math.sqrt(Cbar7 / (Cbar7 + POW_25_7)));

  const a1Prime = (1 + G) * a1;
  const a2Prime = (1 + G) * a2;

  const C1Prime = Math.hypot(a1Prime, b1);
  const C2Prime = Math.hypot(a2Prime, b2);

  const h1Prime = computeHuePrime(a1Prime, b1);
  const h2Prime = computeHuePrime(a2Prime, b2);

  const dLPrime = L2 - L1;
  const dCPrime = C2Prime - C1Prime;

  const CPrimeProd = C1Prime * C2Prime;
  let dhPrime: number;
  if (CPrimeProd === 0) {
    dhPrime = 0;
  } else {
    const hDiff = h2Prime - h1Prime;
    if (Math.abs(hDiff) <= 180) {
      dhPrime = hDiff;
    } else if (hDiff > 180) {
      dhPrime = hDiff - 360;
    } else {
      dhPrime = hDiff + 360;
    }
  }

  const dHPrime = 2 * Math.sqrt(CPrimeProd) * Math.sin(dhPrime * 0.5 * DEG_TO_RAD);

  const LbarPrime = (L1 + L2) * 0.5;
  const CbarPrime = (C1Prime + C2Prime) * 0.5;

  let HbarPrime: number;
  if (CPrimeProd === 0) {
    HbarPrime = h1Prime + h2Prime;
  } else {
    const hSum = h1Prime + h2Prime;
    if (Math.abs(h1Prime - h2Prime) <= 180) {
      HbarPrime = hSum * 0.5;
    } else if (hSum < 360) {
      HbarPrime = (hSum + 360) * 0.5;
    } else {
      HbarPrime = (hSum - 360) * 0.5;
    }
  }

  const T =
    1 -
    0.17 * Math.cos((HbarPrime - 30) * DEG_TO_RAD) +
    0.24 * Math.cos(2 * HbarPrime * DEG_TO_RAD) +
    0.32 * Math.cos((3 * HbarPrime + 6) * DEG_TO_RAD) -
    0.2 * Math.cos((4 * HbarPrime - 63) * DEG_TO_RAD);

  const dThetaTerm = (HbarPrime - 275) / 25;
  const dTheta = 30 * Math.exp(-(dThetaTerm * dThetaTerm));

  const CbarPrime2 = CbarPrime * CbarPrime;
  const CbarPrime7 = CbarPrime2 * CbarPrime2 * CbarPrime2 * CbarPrime;
  const RC = 2 * Math.sqrt(CbarPrime7 / (CbarPrime7 + POW_25_7));

  const LbarMinus50 = LbarPrime - 50;
  const LbarMinus50Sq = LbarMinus50 * LbarMinus50;
  const SL = 1 + (0.015 * LbarMinus50Sq) / Math.sqrt(20 + LbarMinus50Sq);
  const SC = 1 + 0.045 * CbarPrime;
  const SH = 1 + 0.015 * CbarPrime * T;

  const RT = -Math.sin(2 * dTheta * DEG_TO_RAD) * RC;

  const termL = dLPrime / SL;
  const termC = dCPrime / SC;
  const termH = dHPrime / SH;

  const squared =
    termL * termL + termC * termC + termH * termH + RT * termC * termH;

  return Math.sqrt(Math.max(0, squared));
}

/**
 * Classifies a ΔE₀₀ distance into a quality tier with a German short label.
 */
export function classifyDeltaE(deltaE: number): DeltaEClassification {
  if (deltaE <= 2.0) {
    return { quality: 'excellent', label: 'Sehr gut' };
  }
  if (deltaE <= 5.0) {
    return { quality: 'good', label: 'Gut' };
  }
  if (deltaE <= 10.0) {
    return { quality: 'fair', label: 'Akzeptabel' };
  }
  return { quality: 'poor', label: 'Grob' };
}
