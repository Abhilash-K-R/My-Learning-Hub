import type { NavKey } from '../App.tsx';

interface DashboardPageProps {
  activeNav: NavKey;
  apiStatus: 'checking' | 'online' | 'offline';
}

const STAT_CARDS = [
  { label: 'Total Resources', value: '—' },
  { label: 'In Progress', value: '—' },
  { label: 'Completed', value: '—' },
  { label: 'Pending Tasks', value: '—' },
];

export function DashboardPage({ activeNav, apiStatus }: DashboardPageProps) {
  const formattedDate = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  if (activeNav !== 'dashboard') {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-[#303949] bg-[#202633] p-6">
        <h1 className="text-xl font-semibold capitalize">{activeNav.replace('-', ' ')}</h1>
        <p className="mt-2 text-sm text-[#94A3B8]">
          Module shell ready. Full CRUD, offline IndexedDB persistence, and sync will be implemented
          in the next approved development phases.
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Welcome to My Learning Hub</h1>
          <p className="text-sm text-[#94A3B8]">{formattedDate} (IST)</p>
        </div>
        <span className="inline-flex w-fit items-center rounded-lg border border-[#303949] bg-[#202633] px-3 py-1.5 text-xs text-[#94A3B8]">
          Phase 1 Local Shell · Backend:{' '}
          <strong className="ml-1 text-[#F1F5F9]">{apiStatus}</strong>
        </span>
      </div>

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {STAT_CARDS.map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-[#303949] bg-[#202633] p-4"
          >
            <p className="text-xs font-medium text-[#94A3B8]">{card.label}</p>
            <p className="mt-2 font-mono text-2xl font-semibold text-[#F1F5F9]">{card.value}</p>
          </div>
        ))}
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#303949] bg-[#202633] p-5">
          <h2 className="text-base font-semibold">Continue Learning</h2>
          <p className="mt-2 text-sm text-[#94A3B8]">
            Your active courses, YouTube tutorials, and exact resume timestamps (e.g.{' '}
            <code className="font-mono text-[#F59E0B]">01:25:30</code>) will appear here once Phase
            2 is implemented.
          </p>
        </div>
        <div className="rounded-xl border border-[#303949] bg-[#202633] p-5">
          <h2 className="text-base font-semibold">Architecture & Safety Status</h2>
          <ul className="mt-2 space-y-1.5 text-sm text-[#94A3B8]">
            <li>• Local-only Phase 1 scaffold (₹0 spent, no cloud accounts created)</li>
            <li>• Google OAuth & Neon PostgreSQL wiring deferred to Phase 1b</li>
            <li>• All 13 modules mapped in responsive dark theme shell</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
