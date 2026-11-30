import { useRegisterSW } from 'virtual:pwa-register/react';

export function UpdateBanner() {
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW();

  if (!needRefresh) {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed inset-x-0 bottom-0 z-50 px-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
    >
      <div className="mx-auto flex max-w-md flex-col gap-3 rounded-2xl bg-indigo-950 p-4 text-white shadow-xl ring-1 ring-white/15 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm font-medium leading-snug">
          Neue Daten / Update verfügbar
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              void updateServiceWorker(true);
            }}
            className="min-h-[44px] flex-1 rounded-xl bg-amber-400 px-4 py-2 text-sm font-semibold text-indigo-950 transition active:scale-[0.98] sm:flex-none"
          >
            Jetzt aktualisieren
          </button>
          <button
            type="button"
            onClick={() => setNeedRefresh(false)}
            className="min-h-[44px] rounded-xl bg-white/10 px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/15 active:scale-[0.98]"
          >
            Später
          </button>
        </div>
      </div>
    </div>
  );
}
