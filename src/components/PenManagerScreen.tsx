import { useMemo, useState } from 'react';
import { comparePenCodes } from '../lib/matcher';
import type { PenSet, PenSetMeta, UserSettings } from '../lib/types';

interface PenManagerScreenProps {
  penSetMetas: PenSetMeta[];
  penSets: PenSet[];
  settings: UserSettings;
  disabledPens: string[];
  onBack: () => void;
  onToggleSet: (setId: string) => void;
  onToggleExcludedTag: (tag: string) => void;
  onToggleDisabledPen: (penId: string) => void;
}

const TAG_LABELS: Record<string, string> = {
  metallic: 'Metallic ausschließen',
  neon: 'Neon ausschließen',
};

export function PenManagerScreen({
  penSetMetas,
  penSets,
  settings,
  disabledPens,
  onBack,
  onToggleSet,
  onToggleExcludedTag,
  onToggleDisabledPen,
}: PenManagerScreenProps) {
  const [selectedSetId, setSelectedSetId] = useState<string>(
    penSets[0]?.id ?? penSetMetas[0]?.id ?? '',
  );
  const [searchQuery, setSearchQuery] = useState('');
  const [onlyEmpty, setOnlyEmpty] = useState(false);

  const disabledSet = useMemo(() => new Set(disabledPens), [disabledPens]);
  const activeSetIds = useMemo(
    () => new Set(settings.activeSetIds),
    [settings.activeSetIds],
  );
  const excludedTagsSet = useMemo(
    () => new Set(settings.excludedTags),
    [settings.excludedTags],
  );

  const availableTags = useMemo(() => {
    const tags = new Set<string>(['metallic', 'neon']);
    for (const set of penSets) {
      for (const pen of set.pens) {
        for (const tag of pen.tags) {
          tags.add(tag);
        }
      }
    }
    return Array.from(tags).sort();
  }, [penSets]);

  const currentPenSet =
    penSets.find((s) => s.id === selectedSetId) ?? penSets[0] ?? null;

  const filteredPens = useMemo(() => {
    if (!currentPenSet) {
      return [];
    }
    const query = searchQuery.trim().toLowerCase();
    return [...currentPenSet.pens]
      .sort((a, b) => comparePenCodes(a.code, b.code))
      .filter((pen) => {
        if (onlyEmpty && !disabledSet.has(pen.id)) {
          return false;
        }
        if (query && !pen.code.toLowerCase().includes(query)) {
          return false;
        }
        return true;
      });
  }, [currentPenSet, disabledSet, onlyEmpty, searchQuery]);

  return (
    <div className="min-h-dvh bg-neutral-50 text-neutral-900">
      <header className="sticky top-0 z-20 border-b border-neutral-200 bg-white/95 backdrop-blur pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-lg items-center justify-between gap-3 px-4 py-2.5">
          <button
            type="button"
            onClick={onBack}
            aria-label="Zurück"
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-xl border border-neutral-300 bg-white px-3 text-sm font-semibold text-neutral-900 transition hover:bg-neutral-100 active:scale-[0.98]"
          >
            ← Zurück
          </button>

          <h1 className="truncate text-base font-bold text-neutral-900">
            Meine Stifte
          </h1>

          <span className="shrink-0 rounded-full bg-neutral-100 px-2.5 py-1 text-xs font-semibold text-neutral-700">
            {disabledPens.length} leer
          </span>
        </div>
      </header>

      <main className="mx-auto flex max-w-lg flex-col gap-4 px-4 pt-4 pb-[max(2rem,env(safe-area-inset-bottom))]">
        <section className="rounded-2xl border border-neutral-200 bg-white p-4 shadow-2xs">
          <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-neutral-500">
            Aktive Stift-Sets
          </h2>
          <div className="flex flex-col gap-2">
            {penSetMetas.map((meta) => {
              const isChecked = activeSetIds.has(meta.id);
              const loadedSet = penSets.find((s) => s.id === meta.id);
              const totalCount = loadedSet?.pens.length ?? meta.count;
              const emptyInSet =
                loadedSet?.pens.filter((p) => disabledSet.has(p.id)).length ??
                0;

              return (
                <label
                  key={meta.id}
                  className="flex min-h-[48px] cursor-pointer items-center justify-between gap-3 rounded-xl border border-neutral-200 px-3 py-2 transition hover:bg-neutral-50"
                >
                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      checked={isChecked}
                      onChange={() => onToggleSet(meta.id)}
                      className="h-5 w-5 rounded border-neutral-300 accent-neutral-900"
                    />
                    <div>
                      <p className="text-sm font-semibold text-neutral-900">
                        {meta.name}
                      </p>
                      <p className="text-xs text-neutral-500">
                        {totalCount} Stifte
                        {emptyInSet > 0 ? ` · ${emptyInSet} leer` : ''}
                      </p>
                    </div>
                  </div>
                </label>
              );
            })}
          </div>
        </section>

        <section className="rounded-2xl border border-neutral-200 bg-white p-4 shadow-2xs">
          <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-neutral-500">
            Sonderfarben-Filter
          </h2>
          <div className="flex flex-col gap-2">
            {availableTags.map((tag) => {
              const isExcluded = excludedTagsSet.has(tag);
              const label = TAG_LABELS[tag] ?? `${tag} ausschließen`;

              return (
                <label
                  key={tag}
                  className="flex min-h-[44px] cursor-pointer items-center justify-between gap-3 rounded-xl border border-neutral-200 px-3 py-2 transition hover:bg-neutral-50"
                >
                  <span className="text-sm font-medium text-neutral-900">
                    {label}
                  </span>
                  <input
                    type="checkbox"
                    checked={isExcluded}
                    onChange={() => onToggleExcludedTag(tag)}
                    className="h-5 w-5 rounded border-neutral-300 accent-neutral-900"
                  />
                </label>
              );
            })}
          </div>
        </section>

        <section className="overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-2xs">
          <div className="border-b border-neutral-200 p-4">
            <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-neutral-500">
              Einzelne Stifte als leer markieren
            </h2>

            <div className="flex flex-wrap gap-1.5">
              {penSets.map((set) => {
                const active = currentPenSet?.id === set.id;
                return (
                  <button
                    key={set.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedSetId(set.id)}
                    className={`min-h-[44px] rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'border-neutral-900 bg-neutral-900 text-white'
                        : 'border-neutral-200 bg-neutral-50 text-neutral-700 hover:bg-neutral-100'
                    }`}
                  >
                    {set.name}
                  </button>
                );
              })}
            </div>

            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <input
                type="search"
                aria-label="Stift-Code suchen"
                placeholder="Code suchen (z. B. R 389, BG-902)…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-neutral-300 bg-neutral-50 px-3 py-2 text-base text-neutral-900 placeholder:text-neutral-400 focus:border-neutral-900 focus:bg-white focus:outline-none"
              />
              <button
                type="button"
                aria-pressed={onlyEmpty}
                onClick={() => setOnlyEmpty((prev) => !prev)}
                className={`min-h-[44px] shrink-0 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                  onlyEmpty
                    ? 'border-neutral-900 bg-neutral-900 text-white'
                    : 'border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100'
                }`}
              >
                Nur leere ({disabledPens.length})
              </button>
            </div>
          </div>

          {filteredPens.length === 0 ? (
            <p className="p-6 text-center text-sm text-neutral-500">
              Keine Stifte für diese Suche gefunden.
            </p>
          ) : (
            <ul className="divide-y divide-neutral-100">
              {filteredPens.map((pen) => {
                const isDisabled = disabledSet.has(pen.id);
                return (
                  <li
                    key={pen.id}
                    className={`flex items-center gap-3 px-4 py-2.5 ${
                      isDisabled ? 'bg-neutral-50/90' : ''
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-8 w-8 shrink-0 rounded-full ring-1 ring-black/15 ${
                        isDisabled ? 'opacity-40' : ''
                      }`}
                      style={{ backgroundColor: pen.hex }}
                    />
                    <div className="min-w-0 flex-1">
                      <p
                        className={`text-sm font-bold ${
                          isDisabled
                            ? 'text-neutral-400 line-through'
                            : 'text-neutral-900'
                        }`}
                      >
                        {pen.code}
                      </p>
                      {pen.tags.length > 0 && (
                        <p className="text-[11px] text-neutral-500">
                          {pen.tags.join(', ')}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      aria-pressed={isDisabled}
                      aria-label={`${pen.code} ${
                        isDisabled ? 'wieder aktivieren' : 'als leer markieren'
                      }`}
                      onClick={() => onToggleDisabledPen(pen.id)}
                      className={`min-h-[44px] shrink-0 rounded-xl border px-3.5 py-2 text-xs font-semibold transition active:scale-[0.97] ${
                        isDisabled
                          ? 'border-rose-300 bg-rose-50 text-rose-900 hover:bg-rose-100'
                          : 'border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100'
                      }`}
                    >
                      {isDisabled ? 'Leer' : 'Aktiv'}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
