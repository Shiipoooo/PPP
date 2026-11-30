import { UpdateBanner } from './components/UpdateBanner';

export function App() {
  return (
    <div className="min-h-dvh bg-slate-50 text-slate-900 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1.5rem,env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))]">
      <div className="mx-auto flex max-w-md flex-col gap-6 py-4">
        <header className="flex items-center gap-3">
          <div
            aria-hidden="true"
            className="grid h-11 w-11 shrink-0 grid-cols-2 gap-1 rounded-2xl bg-indigo-950 p-2 shadow-sm"
          >
            <span className="rounded-full bg-rose-400" />
            <span className="rounded-full bg-amber-300" />
            <span className="rounded-full bg-emerald-400" />
            <span className="rounded-full bg-sky-400" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">
              Ausmalbuch-Stift-Matcher
            </h1>
            <p className="text-xs font-medium text-slate-500">
              Hachette Coloriages Mystères · Offline-PWA
            </p>
          </div>
        </header>

        <main className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            PWA-Grundgerüst bereit
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Die App-Shell ist für die Offline-Nutzung auf dem iPhone und das
            Deployment über GitHub Pages eingerichtet. Stift-Sets, Bücher und
            das CIEDE2000-Matching folgen in den nächsten Ausbaustufen.
          </p>
        </main>
      </div>

      <UpdateBanner />
    </div>
  );
}

export default App;
