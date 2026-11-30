import { useEffect } from 'react';
import {
  formatDeltaE,
  getContrastTextColor,
  getQualityMeta,
} from '../lib/colorUi';
import type { SwatchMatch } from '../lib/types';

interface SplitCompareModalProps {
  match: SwatchMatch;
  isCurrentPenDisabled: boolean;
  onClose: () => void;
  onSelectAlternative: (penId: string) => void;
  onResetOverride: () => void;
  onTogglePenEmpty: (penId: string) => void;
}

export function SplitCompareModal({
  match,
  isCurrentPenDisabled,
  onClose,
  onSelectAlternative,
  onResetOverride,
  onTogglePenEmpty,
}: SplitCompareModalProps) {
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const leftTextColor = getContrastTextColor(match.swatch.lab);
  const rightTextColor = match.pen
    ? getContrastTextColor(match.pen.lab)
    : '#111827';
  const qualityMeta =
    match.quality !== null ? getQualityMeta(match.quality) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/45 sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="split-modal-title"
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[90dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl pb-[max(1rem,env(safe-area-inset-bottom))]"
      >
        <div className="flex items-center justify-between border-b border-neutral-200 px-4 py-3">
          <div className="min-w-0">
            <h2
              id="split-modal-title"
              className="truncate text-base font-bold text-neutral-900"
            >
              Farbvergleich · Feld {match.swatch.label}
            </h2>
            <p className="text-xs text-neutral-500">
              {match.pen
                ? `${match.pen.code} (${match.penSetName})${
                    match.deltaE !== null ? ` · ${formatDeltaE(match.deltaE)}` : ''
                  }`
                : 'Kein Stift ausgewählt'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Vergleich schließen"
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-xl border border-neutral-200 bg-neutral-50 text-base font-semibold text-neutral-700 hover:bg-neutral-100 active:scale-[0.96]"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 pt-4">
          <div className="flex h-28 w-full overflow-hidden rounded-2xl ring-1 ring-black/15">
            <div
              className="flex w-1/2 flex-col justify-between p-3"
              style={{
                backgroundColor: match.swatch.hex,
                color: leftTextColor,
              }}
            >
              <span className="text-xs font-semibold uppercase tracking-wide opacity-85">
                Buch · Feld {match.swatch.label}
              </span>
              <span className="font-mono text-xs font-semibold">
                {match.swatch.hex}
              </span>
            </div>
            <div
              className="flex w-1/2 flex-col justify-between p-3 text-right"
              style={{
                backgroundColor: match.pen?.hex ?? '#e5e5e5',
                color: rightTextColor,
              }}
            >
              <span className="text-xs font-semibold uppercase tracking-wide opacity-85">
                {match.pen ? match.penSetName : 'Kein Stift'}
              </span>
              <div>
                <p className="text-base font-bold leading-tight">
                  {match.pen?.code ?? '—'}
                </p>
                {match.pen && (
                  <p className="font-mono text-xs opacity-85">
                    {match.pen.hex}
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            {qualityMeta && match.deltaE !== null && (
              <span
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold ${qualityMeta.badgeClass}`}
              >
                <span
                  aria-hidden="true"
                  className={`h-2 w-2 rounded-full ${qualityMeta.dotClass}`}
                />
                {qualityMeta.label} · {formatDeltaE(match.deltaE)}
              </span>
            )}
            {match.isDuplicate && (
              <span className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900">
                {match.usageCount}× im Motiv verwendet
              </span>
            )}
            {match.isOverride && (
              <span className="rounded-lg border border-neutral-300 bg-neutral-100 px-2.5 py-1 text-xs font-semibold text-neutral-800">
                Manuelle Wahl
              </span>
            )}
            {match.isOverrideUnavailable && (
              <span className="rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-800">
                Gewählter Stift leer / inaktiv
              </span>
            )}
          </div>

          <div className="mt-3 flex flex-wrap gap-2">
            {match.isOverride && (
              <button
                type="button"
                onClick={onResetOverride}
                className="min-h-[44px] flex-1 rounded-xl border border-neutral-300 bg-white px-3 py-2 text-xs font-semibold text-neutral-900 transition hover:bg-neutral-100 active:scale-[0.98]"
              >
                Auf Best-Match zurücksetzen
              </button>
            )}
            {match.pen && (
              <button
                type="button"
                onClick={() => {
                  if (match.pen) {
                    onTogglePenEmpty(match.pen.id);
                  }
                }}
                className={`min-h-[44px] flex-1 rounded-xl border px-3 py-2 text-xs font-semibold transition active:scale-[0.98] ${
                  isCurrentPenDisabled
                    ? 'border-emerald-300 bg-emerald-50 text-emerald-900 hover:bg-emerald-100'
                    : 'border-rose-300 bg-rose-50 text-rose-900 hover:bg-rose-100'
                }`}
              >
                {isCurrentPenDisabled
                  ? 'Stift wieder aktivieren'
                  : 'Stift als leer markieren'}
              </button>
            )}
          </div>

          <div className="mt-4 pb-2">
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">
              Top-{match.alternatives.length} Alternativen
            </h3>
            {match.alternatives.length === 0 ? (
              <p className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 text-center text-xs text-neutral-500">
                Keine verfügbaren Alternativen im aktiven Stift-Pool.
              </p>
            ) : (
              <ul className="flex flex-col gap-2">
                {match.alternatives.map((alt) => {
                  const isCurrent = match.pen?.id === alt.pen.id;
                  const altQuality = getQualityMeta(alt.quality);

                  return (
                    <li key={alt.pen.id}>
                      <button
                        type="button"
                        onClick={() => onSelectAlternative(alt.pen.id)}
                        className={`flex min-h-[52px] w-full items-center gap-3 rounded-xl border p-2.5 text-left transition active:scale-[0.99] ${
                          isCurrent
                            ? 'border-neutral-900 bg-neutral-100'
                            : 'border-neutral-200 bg-white hover:bg-neutral-50'
                        }`}
                      >
                        <div
                          aria-hidden="true"
                          className="flex h-10 w-14 shrink-0 overflow-hidden rounded-lg ring-1 ring-black/15"
                        >
                          <span
                            className="h-full w-1/2"
                            style={{ backgroundColor: match.swatch.hex }}
                          />
                          <span
                            className="h-full w-1/2"
                            style={{ backgroundColor: alt.pen.hex }}
                          />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-baseline gap-2">
                            <span className="text-sm font-bold text-neutral-900">
                              {alt.pen.code}
                            </span>
                            <span className="truncate text-xs text-neutral-500">
                              {alt.penSetName}
                            </span>
                          </div>
                          {alt.pen.tags.length > 0 && (
                            <p className="mt-0.5 text-[11px] text-neutral-500">
                              {alt.pen.tags.join(', ')}
                            </p>
                          )}
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <span
                            className={`rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${altQuality.badgeClass}`}
                          >
                            {formatDeltaE(alt.deltaE)}
                          </span>
                          {isCurrent && (
                            <span className="text-[11px] font-semibold text-neutral-800">
                              Aktiv
                            </span>
                          )}
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
