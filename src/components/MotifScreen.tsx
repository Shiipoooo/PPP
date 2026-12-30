import { useMemo, useState } from 'react';
import { useWakeLock } from '../hooks/useWakeLock';
import {
  formatDeltaE,
  formatMotifNumber,
  getContrastTextColor,
  getQualityMeta,
} from '../lib/colorUi';
import {
  buildShoppingList,
  isBlackOnlySwatch,
  matchMotif,
} from '../lib/matcher';
import type {
  Book,
  Motif,
  MotifProgress,
  PenSet,
  SwatchMatch,
  UserSettings,
} from '../lib/types';
import { SplitCompareModal } from './SplitCompareModal';

type MotifViewTab = 'legend' | 'shopping';

interface MotifScreenProps {
  book: Book;
  motif: Motif;
  penSets: PenSet[];
  settings: UserSettings;
  disabledPens: string[];
  progress: MotifProgress;
  onBack: () => void;
  onOpenPenManager: () => void;
  onToggleCheckedLabel: (label: string) => void;
  onSetCheckedLabels: (labels: string[]) => void;
  onSelectOverride: (label: string, penId: string) => void;
  onClearOverride: (label: string) => void;
  onToggleDisabledPen: (penId: string) => void;
}

export function MotifScreen({
  book,
  motif,
  penSets,
  settings,
  disabledPens,
  progress,
  onBack,
  onOpenPenManager,
  onToggleCheckedLabel,
  onSetCheckedLabels,
  onSelectOverride,
  onClearOverride,
  onToggleDisabledPen,
}: MotifScreenProps) {
  const [activeTab, setActiveTab] = useState<MotifViewTab>('legend');
  const [selectedLabel, setSelectedLabel] = useState<string | null>(null);
  const [undoCheckedLabels, setUndoCheckedLabels] = useState<string[] | null>(
    null,
  );
  const wakeLock = useWakeLock();

  const matches = useMemo(
    () =>
      matchMotif(motif.swatches, {
        penSets,
        activeSetIds: settings.activeSetIds,
        disabledPens,
        excludedTags: settings.excludedTags,
        overrides: progress.overrides,
      }),
    [
      disabledPens,
      motif.swatches,
      penSets,
      progress.overrides,
      settings.activeSetIds,
      settings.excludedTags,
    ],
  );

  const shoppingGroups = useMemo(() => buildShoppingList(matches), [matches]);

  const checkedSet = useMemo(
    () => new Set(progress.checkedLabels),
    [progress.checkedLabels],
  );

  const disabledSet = useMemo(() => new Set(disabledPens), [disabledPens]);

  const checkedCount = useMemo(
    () => motif.swatches.filter((s) => checkedSet.has(s.label)).length,
    [checkedSet, motif.swatches],
  );

  const activeMatch: SwatchMatch | null = useMemo(
    () =>
      selectedLabel === null
        ? null
        : (matches.find((m) => m.swatch.label === selectedLabel) ?? null),
    [matches, selectedLabel],
  );

  const isAllDone =
    motif.swatches.length > 0 && checkedCount >= motif.swatches.length;

  const hasAnyMatchedPen = matches.some((m) => m.pen !== null);
  const unmatchedCount = matches.filter((m) => m.pen === null).length;
  const unmatchedBlackCount = matches.filter(
    (m, idx) => m.pen === null && isBlackOnlySwatch(m.swatch, idx),
  ).length;
  const unmatchedRegularCount = unmatchedCount - unmatchedBlackCount;

  return (
    <div className="min-h-dvh bg-neutral-50 text-neutral-900">
      <header className="sticky top-0 z-20 border-b border-neutral-200 bg-white/95 backdrop-blur pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-lg flex-col gap-2.5 px-4 py-2.5">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onBack}
              aria-label="Zurück zur Übersicht"
              className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-xl border border-neutral-300 bg-white px-3 text-sm font-semibold text-neutral-900 transition hover:bg-neutral-100 active:scale-[0.98]"
            >
              ← Zurück
            </button>

            <div className="min-w-0 flex-1 text-center">
              <p className="truncate text-xs font-medium text-neutral-500">
                {book.title}
              </p>
              <h1 className="truncate text-base font-bold text-neutral-900">
                Motiv #{formatMotifNumber(motif)}{' '}
                <span className="font-semibold text-neutral-500">
                  · {checkedCount} / {motif.swatches.length} fertig
                </span>
              </h1>
            </div>

            <button
              type="button"
              onClick={() => {
                void wakeLock.toggle();
              }}
              disabled={!wakeLock.isSupported}
              aria-label={
                wakeLock.isSupported
                  ? 'Bildschirm wach halten'
                  : 'Bildschirm wach halten nicht unterstützt'
              }
              aria-pressed={wakeLock.isActive}
              title={
                wakeLock.isSupported
                  ? wakeLock.isActive
                    ? 'Bildschirm bleibt wach'
                    : 'Bildschirm wach halten'
                  : 'Wake Lock in diesem Browser nicht verfügbar'
              }
              className={`inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-xl border px-2.5 text-xs font-semibold transition active:scale-[0.98] ${
                !wakeLock.isSupported
                  ? 'cursor-not-allowed border-neutral-200 bg-neutral-100 text-neutral-400'
                  : wakeLock.isActive
                    ? 'border-neutral-900 bg-neutral-900 text-white'
                    : 'border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100'
              }`}
            >
              {wakeLock.isActive ? '☀ Wach' : '☀'}
            </button>
          </div>

          <div
            role="tablist"
            aria-label="Motiv-Ansicht"
            className="grid grid-cols-2 gap-1.5 rounded-xl bg-neutral-100 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'legend'}
              onClick={() => setActiveTab('legend')}
              className={`min-h-[44px] rounded-lg px-3 py-2 text-sm font-semibold transition ${
                activeTab === 'legend'
                  ? 'bg-white text-neutral-900 shadow-xs'
                  : 'text-neutral-600 hover:text-neutral-900'
              }`}
            >
              Legende (1..z)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'shopping'}
              onClick={() => setActiveTab('shopping')}
              className={`min-h-[44px] rounded-lg px-3 py-2 text-sm font-semibold transition ${
                activeTab === 'shopping'
                  ? 'bg-white text-neutral-900 shadow-xs'
                  : 'text-neutral-600 hover:text-neutral-900'
              }`}
            >
              Stifte raussuchen
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-lg flex-col gap-3 px-4 pt-3 pb-[max(2rem,env(safe-area-inset-bottom))]">
        {motif.swatches.length > 0 &&
          (isAllDone ? (
            <div
              role="status"
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-950"
            >
              <span className="font-semibold text-emerald-800">
                ✓ Seite fertig
              </span>
              <div className="flex items-center gap-2">
                {undoCheckedLabels !== null && (
                  <button
                    type="button"
                    onClick={() => {
                      onSetCheckedLabels(undoCheckedLabels);
                      setUndoCheckedLabels(null);
                    }}
                    className="min-h-[44px] rounded-xl border border-emerald-300 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-900 transition hover:bg-emerald-100 active:scale-[0.98]"
                  >
                    Rückgängig
                  </button>
                )}
                <button
                  type="button"
                  onClick={onBack}
                  className="min-h-[44px] rounded-xl bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-800 active:scale-[0.98]"
                >
                  Zur Übersicht
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => {
                setUndoCheckedLabels([...progress.checkedLabels]);
                onSetCheckedLabels(motif.swatches.map((s) => s.label));
              }}
              className="min-h-[44px] w-full rounded-2xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-emerald-700 active:scale-[0.98]"
            >
              ✓ Fertig – Alle Farben abhaken
            </button>
          ))}

        {!hasAnyMatchedPen && (
          <div
            role="status"
            className="flex flex-col gap-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
          >
            <p className="font-semibold">Keine aktiven Stifte verfügbar</p>
            <p className="text-xs leading-relaxed text-amber-900">
              Mit den aktuellen Set-, Tag- oder Leer-Filtern steht kein Stift für
              das Matching bereit.
            </p>
            <div>
              <button
                type="button"
                onClick={onOpenPenManager}
                className="min-h-[44px] rounded-xl bg-neutral-900 px-4 py-2 text-xs font-semibold text-white transition active:scale-[0.98]"
              >
                Meine Stifte anpassen
              </button>
            </div>
          </div>
        )}

        {hasAnyMatchedPen &&
          unmatchedBlackCount > 0 &&
          unmatchedRegularCount === 0 && (
            <div
              role="status"
              className="flex flex-col gap-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
            >
              <p className="font-semibold">Kein schwarzer Stift verfügbar</p>
              <p className="text-xs leading-relaxed text-amber-900">
                Für Farbe 1 werden nur schwarze Stifte verwendet. Aktiviere ein
                Set mit schwarzem Stift oder reaktiviere deinen schwarzen Stift
                unter „Meine Stifte“.
              </p>
              <div>
                <button
                  type="button"
                  onClick={onOpenPenManager}
                  className="min-h-[44px] rounded-xl bg-neutral-900 px-4 py-2 text-xs font-semibold text-white transition active:scale-[0.98]"
                >
                  Meine Stifte anpassen
                </button>
              </div>
            </div>
          )}

        {hasAnyMatchedPen && unmatchedRegularCount > 0 && (
          <div
            role="status"
            className="flex flex-col gap-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
          >
            <p className="font-semibold">
              Zu wenige aktive Stifte für alle Felder
            </p>
            <p className="text-xs leading-relaxed text-amber-900">
              Jeder Stift wird pro Motiv höchstens einmal verwendet. Für{' '}
              {unmatchedRegularCount}{' '}
              {unmatchedRegularCount === 1 ? 'Feld fehlt' : 'Felder fehlen'}{' '}
              noch freie Stifte.
              {unmatchedBlackCount > 0
                ? ' Zusätzlich ist kein schwarzer Stift für Farbe 1 verfügbar.'
                : ''}
            </p>
            <div>
              <button
                type="button"
                onClick={onOpenPenManager}
                className="min-h-[44px] rounded-xl bg-neutral-900 px-4 py-2 text-xs font-semibold text-white transition active:scale-[0.98]"
              >
                Meine Stifte anpassen
              </button>
            </div>
          </div>
        )}

        {activeTab === 'legend' ? (
          <ul aria-label="Farblegende" className="flex flex-col gap-2.5">
            {matches.map((match, idx) => {
              const isChecked = checkedSet.has(match.swatch.label);
              const labelColor = getContrastTextColor(match.swatch.lab);
              const qualityMeta =
                match.quality !== null ? getQualityMeta(match.quality) : null;
              const isBlackOnly = isBlackOnlySwatch(match.swatch, idx);

              return (
                <li
                  key={match.swatch.label}
                  className={`flex items-stretch gap-2 rounded-2xl border p-2 transition ${
                    isChecked
                      ? 'border-neutral-200 bg-neutral-100/75 opacity-60'
                      : 'border-neutral-200 bg-white shadow-2xs'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedLabel(match.swatch.label)}
                    aria-label={`Farbe ${match.swatch.label} vergleichen und anpassen`}
                    className="flex min-h-[56px] min-w-0 flex-1 items-center gap-2.5 rounded-xl p-1 text-left transition hover:bg-neutral-50 active:scale-[0.99]"
                  >
                    <span
                      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-base font-bold ring-1 ring-black/10"
                      style={{
                        backgroundColor: match.swatch.hex,
                        color: labelColor,
                      }}
                    >
                      {match.swatch.label}
                    </span>

                    <div
                      aria-hidden="true"
                      className="flex h-11 w-14 shrink-0 overflow-hidden rounded-lg ring-1 ring-black/15"
                    >
                      <span
                        className="h-full w-1/2"
                        style={{ backgroundColor: match.swatch.hex }}
                      />
                      <span
                        className="h-full w-1/2"
                        style={{
                          backgroundColor: match.pen?.hex ?? '#e5e5e5',
                        }}
                      />
                    </div>

                    <div className="min-w-0 flex-1">
                      {match.pen ? (
                        <>
                          <div className="flex flex-wrap items-baseline gap-x-2">
                            <span className="text-base font-bold leading-tight text-neutral-900">
                              {match.pen.code}
                            </span>
                            <span className="truncate text-xs font-medium text-neutral-500">
                              {match.penSetName}
                            </span>
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-1.5">
                            {qualityMeta && match.deltaE !== null && (
                              <span
                                className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${qualityMeta.badgeClass}`}
                              >
                                <span
                                  aria-hidden="true"
                                  className={`h-1.5 w-1.5 rounded-full ${qualityMeta.dotClass}`}
                                />
                                {qualityMeta.label} ·{' '}
                                {formatDeltaE(match.deltaE)}
                              </span>
                            )}
                            {match.isDuplicate && (
                              <span className="rounded-md border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[11px] font-semibold text-amber-900">
                                {match.usageCount}× verwendet
                              </span>
                            )}
                            {match.isOverride && (
                              <span className="rounded-md border border-neutral-300 bg-neutral-100 px-1.5 py-0.5 text-[11px] font-semibold text-neutral-800">
                                Manuell
                              </span>
                            )}
                            {match.isOverrideUnavailable && (
                              <span className="rounded-md border border-rose-300 bg-rose-50 px-1.5 py-0.5 text-[11px] font-semibold text-rose-800">
                                Stift leer / inaktiv
                              </span>
                            )}
                          </div>
                        </>
                      ) : (
                        <p className="text-sm font-medium text-neutral-500">
                          {isBlackOnly
                            ? 'Kein schwarzer Stift verfügbar'
                            : hasAnyMatchedPen
                              ? 'Kein freier Stift mehr verfügbar'
                              : 'Kein passender Stift aktiv'}
                        </p>
                      )}
                    </div>
                  </button>

                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={isChecked}
                    aria-label={`Farbe ${match.swatch.label} als fertig markieren`}
                    onClick={() => {
                      setUndoCheckedLabels(null);
                      onToggleCheckedLabel(match.swatch.label);
                    }}
                    className={`flex min-h-[48px] min-w-[48px] shrink-0 items-center justify-center self-center rounded-xl border transition active:scale-[0.95] ${
                      isChecked
                        ? 'border-emerald-600 bg-emerald-600 text-white'
                        : 'border-neutral-300 bg-white text-neutral-400 hover:border-neutral-400'
                    }`}
                  >
                    <span aria-hidden="true" className="text-lg font-bold">
                      {isChecked ? '✓' : ''}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : shoppingGroups.length === 0 ? (
          <div className="rounded-2xl border border-neutral-200 bg-white p-6 text-center text-sm text-neutral-600">
            Keine Stifte zum Raussuchen gefunden.
          </div>
        ) : (
          <div aria-label="Stifte raussuchen" className="flex flex-col gap-4">
            {shoppingGroups.map((group) => (
              <section
                key={group.penSetId}
                className="overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-2xs"
              >
                <header className="flex items-center justify-between border-b border-neutral-200 bg-neutral-100/80 px-4 py-2.5">
                  <h2 className="text-sm font-bold text-neutral-900">
                    {group.penSetName}
                  </h2>
                  <span className="text-xs font-semibold text-neutral-600">
                    {group.items.length}{' '}
                    {group.items.length === 1 ? 'Stift' : 'Stifte'}
                  </span>
                </header>
                <ul className="divide-y divide-neutral-100">
                  {group.items.map((item) => {
                    const doneLabels = item.labels.filter((lbl) =>
                      checkedSet.has(lbl),
                    ).length;
                    const allDone =
                      item.labels.length > 0 &&
                      doneLabels === item.labels.length;

                    return (
                      <li
                        key={item.pen.id}
                        className={`flex items-center gap-3 px-4 py-3 ${
                          allDone ? 'opacity-55' : ''
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className="h-9 w-9 shrink-0 rounded-full ring-1 ring-black/15"
                          style={{ backgroundColor: item.pen.hex }}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-base font-bold text-neutral-900">
                              {item.pen.code}
                            </span>
                            {item.isUnavailable && (
                              <span className="rounded-md border border-rose-300 bg-rose-50 px-1.5 py-0.5 text-[11px] font-semibold text-rose-800">
                                Leer / inaktiv
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-neutral-600">
                            für {item.labels.join(', ')}
                          </p>
                        </div>
                        <div className="shrink-0 text-right">
                          {allDone ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                              <span aria-hidden="true">✓</span>
                              Fertig
                            </span>
                          ) : doneLabels > 0 ? (
                            <span className="rounded-full bg-neutral-100 px-2.5 py-1 text-xs font-semibold text-neutral-700">
                              {doneLabels}/{item.labels.length}
                            </span>
                          ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        )}
      </main>

      {activeMatch && (
        <SplitCompareModal
          match={activeMatch}
          isCurrentPenDisabled={
            activeMatch.pen !== null && disabledSet.has(activeMatch.pen.id)
          }
          onClose={() => setSelectedLabel(null)}
          onSelectAlternative={(penId) => {
            onSelectOverride(activeMatch.swatch.label, penId);
            setSelectedLabel(null);
          }}
          onResetOverride={() => {
            onClearOverride(activeMatch.swatch.label);
            setSelectedLabel(null);
          }}
          onTogglePenEmpty={(penId) => {
            onToggleDisabledPen(penId);
          }}
        />
      )}
    </div>
  );
}
