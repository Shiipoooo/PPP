import { useCallback, useEffect, useState } from 'react';
import { HomeScreen } from './components/HomeScreen';
import { MotifScreen } from './components/MotifScreen';
import { PenManagerScreen } from './components/PenManagerScreen';
import { UpdateBanner } from './components/UpdateBanner';
import { loadAllPenSets, loadBook, loadManifest } from './lib/dataLoader';
import {
  clearMotifOverride,
  getAllBookProgress,
  getDisabledPens,
  getStoredSettings,
  saveSettings,
  setCheckedLabels,
  setMotifOverride,
  toggleCheckedLabel,
  toggleDisabledPen,
} from './lib/db';
import type {
  Book,
  Manifest,
  MotifProgress,
  PenSet,
  UserSettings,
} from './lib/types';

type ActiveScreen = 'home' | 'motif' | 'pens';

export function App() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [penSets, setPenSets] = useState<PenSet[]>([]);
  const [selectedBookId, setSelectedBookId] = useState<string>('');
  const [currentBook, setCurrentBook] = useState<Book | null>(null);
  const [bookLoading, setBookLoading] = useState<boolean>(false);

  const [settings, setSettings] = useState<UserSettings>({
    activeSetIds: [],
    excludedTags: [],
  });
  const [disabledPens, setDisabledPens] = useState<string[]>([]);
  const [progressByMotif, setProgressByMotif] = useState<
    Map<number, MotifProgress>
  >(() => new Map());

  const [screen, setScreen] = useState<ActiveScreen>('home');
  const [returnScreen, setReturnScreen] = useState<'home' | 'motif'>('home');
  const [selectedMotifNumber, setSelectedMotifNumber] = useState<number | null>(
    null,
  );

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const loadSelectedBook = useCallback(
    async (nextManifest: Manifest, bookId: string) => {
      const meta =
        nextManifest.books.find((b) => b.id === bookId) ??
        nextManifest.books[0];
      if (!meta) {
        setCurrentBook(null);
        setProgressByMotif(new Map());
        return;
      }

      setBookLoading(true);
      try {
        const [loadedBook, progressList] = await Promise.all([
          loadBook(meta),
          getAllBookProgress(meta.id),
        ]);
        const nextMap = new Map<number, MotifProgress>();
        for (const item of progressList) {
          nextMap.set(item.motifNumber, item);
        }
        setSelectedBookId(meta.id);
        setCurrentBook(loadedBook);
        setProgressByMotif(nextMap);
      } finally {
        setBookLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      setLoading(true);
      setError(null);

      try {
        const loadedManifest = await loadManifest();
        const [loadedPenSets, storedSettings, loadedDisabledPens] =
          await Promise.all([
            loadAllPenSets(loadedManifest),
            getStoredSettings(),
            getDisabledPens(),
          ]);

        const allSetIds = loadedManifest.penSets.map((set) => set.id);
        let effectiveSettings: UserSettings;
        if (storedSettings === null) {
          effectiveSettings = {
            activeSetIds: allSetIds,
            excludedTags: [],
            knownSetIds: allSetIds,
          };
          await saveSettings(effectiveSettings);
        } else {
          const previousKnown = storedSettings.knownSetIds;
          let addedSetIds: string[] = [];

          if (previousKnown !== undefined) {
            addedSetIds = allSetIds.filter((id) => !previousKnown.includes(id));
          } else if (storedSettings.activeSetIds.length > 0) {
            addedSetIds = allSetIds.filter(
              (id) => !storedSettings.activeSetIds.includes(id),
            );
          }

          const needsSave =
            addedSetIds.length > 0 ||
            previousKnown === undefined ||
            allSetIds.some((id) => !previousKnown.includes(id));

          if (needsSave) {
            const nextActive = [
              ...storedSettings.activeSetIds,
              ...addedSetIds.filter(
                (id) => !storedSettings.activeSetIds.includes(id),
              ),
            ];
            effectiveSettings = {
              ...storedSettings,
              activeSetIds: nextActive,
              knownSetIds: allSetIds,
            };
            await saveSettings(effectiveSettings);
          } else {
            effectiveSettings = storedSettings;
          }
        }

        const firstBookMeta = loadedManifest.books[0];
        let loadedBook: Book | null = null;
        const nextProgressMap = new Map<number, MotifProgress>();

        if (firstBookMeta) {
          const [bookData, progressList] = await Promise.all([
            loadBook(firstBookMeta),
            getAllBookProgress(firstBookMeta.id),
          ]);
          loadedBook = bookData;
          for (const item of progressList) {
            nextProgressMap.set(item.motifNumber, item);
          }
        }

        if (cancelled) {
          return;
        }

        setManifest(loadedManifest);
        setPenSets(loadedPenSets);
        setSettings(effectiveSettings);
        setDisabledPens(loadedDisabledPens);
        setSelectedBookId(firstBookMeta?.id ?? '');
        setCurrentBook(loadedBook);
        setProgressByMotif(nextProgressMap);
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : 'Unbekannter Fehler beim Laden der App-Daten.',
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void bootstrap();

    return () => {
      cancelled = true;
    };
  }, [reloadNonce]);

  const handleSelectBook = useCallback(
    async (bookId: string) => {
      if (!manifest || bookId === selectedBookId) {
        return;
      }
      setError(null);
      setSelectedMotifNumber(null);
      try {
        await loadSelectedBook(manifest, bookId);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : 'Das Buch konnte nicht geladen werden.',
        );
      }
    },
    [loadSelectedBook, manifest, selectedBookId],
  );

  const handleToggleSet = useCallback((setId: string) => {
    setSettings((prev) => {
      const nextActive = prev.activeSetIds.includes(setId)
        ? prev.activeSetIds.filter((id) => id !== setId)
        : [...prev.activeSetIds, setId];
      const nextSettings: UserSettings = {
        ...prev,
        activeSetIds: nextActive,
      };
      void saveSettings(nextSettings);
      return nextSettings;
    });
  }, []);

  const handleToggleExcludedTag = useCallback((tag: string) => {
    setSettings((prev) => {
      const nextTags = prev.excludedTags.includes(tag)
        ? prev.excludedTags.filter((item) => item !== tag)
        : [...prev.excludedTags, tag];
      const nextSettings: UserSettings = {
        ...prev,
        excludedTags: nextTags,
      };
      void saveSettings(nextSettings);
      return nextSettings;
    });
  }, []);

  const handleToggleDisabledPen = useCallback(async (penId: string) => {
    const updated = await toggleDisabledPen(penId);
    setDisabledPens(updated);
  }, []);

  const upsertMotifProgress = useCallback((updated: MotifProgress) => {
    setProgressByMotif((prev) => {
      const next = new Map(prev);
      next.set(updated.motifNumber, updated);
      return next;
    });
  }, []);

  const handleToggleCheckedLabel = useCallback(
    async (bookId: string, motifNumber: number, label: string) => {
      const updated = await toggleCheckedLabel(bookId, motifNumber, label);
      upsertMotifProgress(updated);
    },
    [upsertMotifProgress],
  );

  const handleSetCheckedLabels = useCallback(
    async (bookId: string, motifNumber: number, labels: string[]) => {
      const updated = await setCheckedLabels(bookId, motifNumber, labels);
      upsertMotifProgress(updated);
    },
    [upsertMotifProgress],
  );

  const handleSelectOverride = useCallback(
    async (bookId: string, motifNumber: number, label: string, penId: string) => {
      const updated = await setMotifOverride(bookId, motifNumber, label, penId);
      upsertMotifProgress(updated);
    },
    [upsertMotifProgress],
  );

  const handleClearOverride = useCallback(
    async (bookId: string, motifNumber: number, label: string) => {
      const updated = await clearMotifOverride(bookId, motifNumber, label);
      upsertMotifProgress(updated);
    },
    [upsertMotifProgress],
  );

  const selectedMotif =
    currentBook && selectedMotifNumber !== null
      ? (currentBook.motifs.find((m) => m.number === selectedMotifNumber) ??
        null)
      : null;

  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-neutral-50 px-4 text-neutral-900">
        <div className="w-full max-w-sm rounded-2xl border border-neutral-200 bg-white p-6 text-center shadow-xs">
          <p className="text-base font-bold">Stift-Matcher wird geladen…</p>
          <p className="mt-1 text-xs text-neutral-500">
            Farbdaten und Fortschritt werden vorbereitet.
          </p>
        </div>
        <UpdateBanner />
      </div>
    );
  }

  if (error || !manifest) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-neutral-50 px-4 text-neutral-900">
        <div className="w-full max-w-sm rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-xs">
          <h1 className="text-base font-bold text-neutral-900">
            Daten konnten nicht geladen werden
          </h1>
          <p className="mt-2 text-xs leading-relaxed text-neutral-600">
            {error ?? 'Manifest ist nicht verfügbar.'}
          </p>
          <button
            type="button"
            onClick={() => setReloadNonce((n) => n + 1)}
            className="mt-4 min-h-[44px] w-full rounded-xl bg-neutral-900 px-4 py-2 text-sm font-semibold text-white transition active:scale-[0.98]"
          >
            Erneut versuchen
          </button>
        </div>
        <UpdateBanner />
      </div>
    );
  }

  return (
    <>
      {screen === 'pens' ? (
        <PenManagerScreen
          penSetMetas={manifest.penSets}
          penSets={penSets}
          settings={settings}
          disabledPens={disabledPens}
          onBack={() => setScreen(returnScreen)}
          onToggleSet={handleToggleSet}
          onToggleExcludedTag={handleToggleExcludedTag}
          onToggleDisabledPen={(penId) => {
            void handleToggleDisabledPen(penId);
          }}
        />
      ) : screen === 'motif' && currentBook && selectedMotif ? (
        <MotifScreen
          key={`${currentBook.id}:${selectedMotif.number}`}
          book={currentBook}
          motif={selectedMotif}
          penSets={penSets}
          settings={settings}
          disabledPens={disabledPens}
          progress={
            progressByMotif.get(selectedMotif.number) ?? {
              bookId: currentBook.id,
              motifNumber: selectedMotif.number,
              checkedLabels: [],
              overrides: {},
              updatedAt: 0,
            }
          }
          onBack={() => {
            setScreen('home');
            setSelectedMotifNumber(null);
          }}
          onOpenPenManager={() => {
            setReturnScreen('motif');
            setScreen('pens');
          }}
          onToggleCheckedLabel={(label) => {
            void handleToggleCheckedLabel(
              currentBook.id,
              selectedMotif.number,
              label,
            );
          }}
          onSetCheckedLabels={(labels) => {
            void handleSetCheckedLabels(
              currentBook.id,
              selectedMotif.number,
              labels,
            );
          }}
          onSelectOverride={(label, penId) => {
            void handleSelectOverride(
              currentBook.id,
              selectedMotif.number,
              label,
              penId,
            );
          }}
          onClearOverride={(label) => {
            void handleClearOverride(
              currentBook.id,
              selectedMotif.number,
              label,
            );
          }}
          onToggleDisabledPen={(penId) => {
            void handleToggleDisabledPen(penId);
          }}
        />
      ) : (
        <HomeScreen
          books={manifest.books}
          selectedBookId={selectedBookId}
          currentBook={currentBook}
          bookLoading={bookLoading}
          progressByMotif={progressByMotif}
          settings={settings}
          totalPenSetCount={manifest.penSets.length}
          disabledPensCount={disabledPens.length}
          onSelectBook={(bookId) => {
            void handleSelectBook(bookId);
          }}
          onSelectMotif={(motifNumber) => {
            setSelectedMotifNumber(motifNumber);
            setScreen('motif');
          }}
          onOpenPenManager={() => {
            setReturnScreen('home');
            setScreen('pens');
          }}
        />
      )}

      <UpdateBanner />
    </>
  );
}

export default App;
