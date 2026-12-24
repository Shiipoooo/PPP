import { useMemo, useState, type FormEvent } from 'react';
import {
  formatMotifNumber,
  getMotifStatus,
  type MotifStatus,
} from '../lib/colorUi';
import type { Book, BookMeta, MotifProgress, UserSettings } from '../lib/types';

type FilterTab = 'all' | 'in-progress' | 'done';

interface HomeScreenProps {
  books: BookMeta[];
  selectedBookId: string;
  currentBook: Book | null;
  bookLoading: boolean;
  progressByMotif: Map<number, MotifProgress>;
  settings: UserSettings;
  totalPenSetCount: number;
  disabledPensCount: number;
  onSelectBook: (bookId: string) => void;
  onSelectMotif: (motifNumber: number) => void;
  onOpenPenManager: () => void;
}

export function HomeScreen({
  books,
  selectedBookId,
  currentBook,
  bookLoading,
  progressByMotif,
  settings,
  totalPenSetCount,
  disabledPensCount,
  onSelectBook,
  onSelectMotif,
  onOpenPenManager,
}: HomeScreenProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [filterTab, setFilterTab] = useState<FilterTab>('all');

  const motifEntries = useMemo(() => {
    if (!currentBook) {
      return [];
    }
    return currentBook.motifs.map((motif) => {
      const progress = progressByMotif.get(motif.number);
      const checkedCount = progress
        ? motif.swatches.filter((swatch) =>
            progress.checkedLabels.includes(swatch.label),
          ).length
        : 0;
      const totalCount = motif.swatches.length;
      const status: MotifStatus = getMotifStatus(totalCount, checkedCount);
      return {
        motif,
        checkedCount,
        totalCount,
        status,
      };
    });
  }, [currentBook, progressByMotif]);

  const counts = useMemo(() => {
    let inProgress = 0;
    let done = 0;
    for (const entry of motifEntries) {
      if (entry.status === 'in-progress') {
        inProgress++;
      } else if (entry.status === 'done') {
        done++;
      }
    }
    return {
      all: motifEntries.length,
      inProgress,
      done,
    };
  }, [motifEntries]);

  const trimmedQuery = searchQuery.trim();
  const normalizedQuery = trimmedQuery.replace(/\s+/g, '').replace(/[–—]/g, '-');

  const filteredEntries = useMemo(() => {
    return motifEntries.filter((entry) => {
      if (filterTab === 'in-progress' && entry.status !== 'in-progress') {
        return false;
      }
      if (filterTab === 'done' && entry.status !== 'done') {
        return false;
      }
      if (normalizedQuery) {
        const displayRange = formatMotifNumber(entry.motif).replace(/[–—]/g, '-');
        const startStr = String(entry.motif.number);
        const endStr =
          entry.motif.endNumber !== undefined
            ? String(entry.motif.endNumber)
            : '';
        return (
          displayRange.includes(normalizedQuery) ||
          startStr.includes(normalizedQuery) ||
          (endStr !== '' && endStr.includes(normalizedQuery))
        );
      }
      return true;
    });
  }, [filterTab, motifEntries, normalizedQuery]);

  const parsedJumpNumber = /^\d+$/.test(normalizedQuery)
    ? Number.parseInt(normalizedQuery, 10)
    : Number.NaN;
  const exactJumpMotif =
    normalizedQuery !== ''
      ? currentBook?.motifs.find((m) => {
          const displayRange = formatMotifNumber(m).replace(/[–—]/g, '-');
          if (displayRange === normalizedQuery) {
            return true;
          }
          if (Number.isFinite(parsedJumpNumber)) {
            const end = m.endNumber ?? m.number;
            return parsedJumpNumber >= m.number && parsedJumpNumber <= end;
          }
          return false;
        })
      : undefined;

  const handleJumpSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (exactJumpMotif) {
      onSelectMotif(exactJumpMotif.number);
    } else if (filteredEntries.length === 1) {
      onSelectMotif(filteredEntries[0].motif.number);
    }
  };

  const selectedBookMeta =
    books.find((book) => book.id === selectedBookId) ?? books[0];
  const lastMotif = currentBook?.motifs[currentBook.motifs.length - 1];
  const maxMotifNumber =
    lastMotif?.endNumber ??
    lastMotif?.number ??
    selectedBookMeta?.motifCount ??
    100;

  return (
    <div className="min-h-dvh bg-neutral-50 text-neutral-900">
      <header className="sticky top-0 z-20 border-b border-neutral-200 bg-white/95 backdrop-blur pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-lg items-center justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <h1 className="truncate text-lg font-bold tracking-tight text-neutral-900">
              Stift-Matcher
            </h1>
            <p className="truncate text-xs text-neutral-500">
              Coloriages Mystères · {settings.activeSetIds.length}/{totalPenSetCount} Sets aktiv
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenPenManager}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-2 rounded-xl border border-neutral-300 bg-white px-3.5 py-2 text-sm font-semibold text-neutral-900 shadow-xs transition hover:bg-neutral-100 active:scale-[0.98]"
          >
            <span>Meine Stifte</span>
            {disabledPensCount > 0 && (
              <span className="rounded-full bg-neutral-200 px-2 py-0.5 text-xs font-semibold text-neutral-700">
                {disabledPensCount} leer
              </span>
            )}
          </button>
        </div>
      </header>

      <main className="mx-auto flex max-w-lg flex-col gap-4 px-4 pt-4 pb-[max(2rem,env(safe-area-inset-bottom))]">
        {settings.activeSetIds.length === 0 && (
          <div
            role="status"
            className="flex flex-col gap-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
          >
            <p className="font-semibold">Keine Stift-Sets aktiviert</p>
            <p className="text-xs leading-relaxed text-amber-900">
              Alle Stift-Sets sind aktuell deaktiviert. Aktiviere mindestens ein
              Set unter „Meine Stifte“, um Farbtreffer zu berechnen.
            </p>
            <div>
              <button
                type="button"
                onClick={onOpenPenManager}
                className="min-h-[44px] rounded-xl bg-neutral-900 px-4 py-2 text-xs font-semibold text-white transition active:scale-[0.98]"
              >
                Stift-Sets öffnen
              </button>
            </div>
          </div>
        )}

        <section className="rounded-2xl border border-neutral-200 bg-white p-4 shadow-xs">
          <div className="flex flex-col gap-3">
            {books.length > 1 ? (
              <div>
                <label
                  htmlFor="book-select"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-neutral-500"
                >
                  Ausmalbuch
                </label>
                <select
                  id="book-select"
                  aria-label="Buch auswählen"
                  value={selectedBookId}
                  onChange={(e) => onSelectBook(e.target.value)}
                  className="min-h-[44px] w-full rounded-xl border border-neutral-300 bg-neutral-50 px-3 py-2 text-sm font-semibold text-neutral-900 focus:border-neutral-900 focus:bg-white focus:outline-none"
                >
                  {books.map((book) => (
                    <option key={book.id} value={book.id}>
                      {book.title} ({book.motifCount} Motive)
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">
                    Ausmalbuch
                  </p>
                  <p className="text-base font-bold text-neutral-900">
                    {selectedBookMeta?.title ?? 'Buch'}
                  </p>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-neutral-600">
              <span>
                <strong className="font-semibold text-neutral-900">
                  {counts.done}
                </strong>{' '}
                / {counts.all || selectedBookMeta?.motifCount || 0} fertig
              </span>
              <span>
                <strong className="font-semibold text-neutral-900">
                  {counts.inProgress}
                </strong>{' '}
                in Arbeit
              </span>
            </div>
          </div>
        </section>

        <section className="flex flex-col gap-3">
          <form onSubmit={handleJumpSubmit} className="flex gap-2">
            <input
              type="search"
              inputMode="search"
              aria-label="Motiv-Nummer suchen oder öffnen"
              placeholder={`Motiv-Nr. (1–${maxMotifNumber})`}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-neutral-300 bg-white px-3.5 py-2 text-base text-neutral-900 placeholder:text-neutral-400 focus:border-neutral-900 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!exactJumpMotif && filteredEntries.length !== 1}
              className="min-h-[44px] shrink-0 rounded-xl bg-neutral-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-neutral-800 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-neutral-300 disabled:text-neutral-500"
            >
              Öffnen
            </button>
          </form>

          <div
            role="group"
            aria-label="Motive filtern"
            className="grid grid-cols-3 gap-2"
          >
            {(
              [
                { id: 'all', label: 'Alle', count: counts.all },
                {
                  id: 'in-progress',
                  label: 'In Arbeit',
                  count: counts.inProgress,
                },
                { id: 'done', label: 'Fertig', count: counts.done },
              ] as const
            ).map((pill) => {
              const active = filterTab === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setFilterTab(pill.id)}
                  className={`min-h-[44px] rounded-xl border px-2.5 py-2 text-xs font-semibold transition active:scale-[0.98] ${
                    active
                      ? 'border-neutral-900 bg-neutral-900 text-white'
                      : 'border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-100'
                  }`}
                >
                  {pill.label} ({pill.count})
                </button>
              );
            })}
          </div>
        </section>

        {bookLoading ? (
          <div className="rounded-2xl border border-neutral-200 bg-white p-8 text-center text-sm text-neutral-500">
            Lade Motive…
          </div>
        ) : filteredEntries.length === 0 ? (
          <div className="rounded-2xl border border-neutral-200 bg-white p-6 text-center text-sm text-neutral-600">
            Keine Motive für diesen Filter gefunden.
          </div>
        ) : (
          <section
            aria-label="Motiv-Übersicht"
            className="grid grid-cols-4 gap-2 sm:grid-cols-5"
          >
            {filteredEntries.map(
              ({ motif, checkedCount, totalCount, status }) => {
                const progressPct =
                  totalCount > 0
                    ? Math.round((checkedCount / totalCount) * 100)
                    : 0;

                const cardStyle =
                  status === 'done'
                    ? 'border-emerald-300 bg-emerald-50/70 text-emerald-950'
                    : status === 'in-progress'
                      ? 'border-neutral-400 bg-white text-neutral-900'
                      : 'border-neutral-200 bg-white text-neutral-900';

                const motifLabel = formatMotifNumber(motif);
                const isSpread = motif.endNumber !== undefined;

                return (
                  <button
                    key={motif.number}
                    type="button"
                    onClick={() => onSelectMotif(motif.number)}
                    aria-label={`Motiv ${motifLabel}, ${
                      status === 'done'
                        ? 'Fertig'
                        : status === 'in-progress'
                          ? `In Arbeit ${checkedCount} von ${totalCount}`
                          : 'Offen'
                    }`}
                    className={`relative flex min-h-[64px] flex-col items-center justify-between overflow-hidden rounded-xl border p-2 text-center shadow-2xs transition hover:border-neutral-400 active:scale-[0.97] ${cardStyle}`}
                  >
                    <span
                      className={`whitespace-nowrap font-bold leading-tight ${
                        isSpread ? 'text-sm' : 'text-base'
                      }`}
                    >
                      {motifLabel}
                    </span>

                    {status === 'done' ? (
                      <span className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-emerald-700">
                        <span aria-hidden="true">✓</span>
                        <span>Fertig</span>
                      </span>
                    ) : status === 'in-progress' ? (
                      <span className="text-[11px] font-semibold text-neutral-700">
                        {checkedCount}/{totalCount}
                      </span>
                    ) : (
                      <span className="text-[11px] text-neutral-400">
                        {totalCount} F.
                      </span>
                    )}

                    {status === 'in-progress' && (
                      <span
                        aria-hidden="true"
                        className="absolute inset-x-0 bottom-0 h-1 bg-neutral-200"
                      >
                        <span
                          className="block h-full bg-neutral-800"
                          style={{ width: `${progressPct}%` }}
                        />
                      </span>
                    )}
                  </button>
                );
              },
            )}
          </section>
        )}
      </main>
    </div>
  );
}
