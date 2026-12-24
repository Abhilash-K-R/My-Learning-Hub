import { useEffect, useState } from 'react';
import { Search, X } from 'lucide-react';
import type { NavKey } from '../App.tsx';
import { db } from '../database/db.ts';
import { humanizeLabel } from '../utils/format.ts';

interface SearchHit {
  module: string;
  nav: NavKey;
  id: string;
  title: string;
  context: string;
}

interface UniversalSearchModalProps {
  open: boolean;
  onClose: () => void;
  onSelectNav: (key: NavKey) => void;
}

const MODULE_MAP: Array<{ table: string; module: string; nav: NavKey; activeOnly: boolean }> = [
  { table: 'learning_resources', module: 'Resources', nav: 'resources', activeOnly: true },
  { table: 'ai_conversations', module: 'AI Chats', nav: 'conversations', activeOnly: true },
  { table: 'accounts', module: 'Accounts', nav: 'accounts', activeOnly: true },
  { table: 'projects', module: 'Projects', nav: 'projects', activeOnly: true },
  { table: 'learning_tracks', module: 'Tracks', nav: 'roadmaps', activeOnly: true },
  { table: 'roadmap_topics', module: 'Topics', nav: 'roadmaps', activeOnly: true },
  { table: 'tasks', module: 'Tasks', nav: 'tasks', activeOnly: true },
  { table: 'reminders', module: 'Reminders', nav: 'reminders', activeOnly: true },
  { table: 'activity_logs', module: 'Activity', nav: 'activity', activeOnly: false },
  { table: 'weekly_reviews', module: 'Weekly Reviews', nav: 'reviews', activeOnly: true },
  { table: 'focus_sessions', module: 'Focus Sessions', nav: 'focus', activeOnly: true },
];

export function UniversalSearchModal({ open, onClose, onSelectNav }: UniversalSearchModalProps) {
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);

  useEffect(() => {
    if (!open) {
      setQuery('');
      setHits([]);
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    const q = query.trim().toLowerCase();
    if (!q) {
      setHits([]);
      return;
    }

    let cancelled = false;
    void (async () => {
      const results: SearchHit[] = [];
      for (const spec of MODULE_MAP) {
        const rows = await db.table<Record<string, unknown>>(spec.table).toArray();
        for (const r of rows) {
          if (spec.activeOnly && r.deleted_at) continue;
          const haystack = JSON.stringify(r).toLowerCase();
          if (!haystack.includes(q)) continue;
          const title = String(
            r.title ??
              r.objective ??
              r.service_name ??
              r.summary ??
              (r.week_start_date ? `Week of ${r.week_start_date}` : spec.module),
          );
          const context = String(
            r.registered_email ??
              r.resume_point ??
              r.platform ??
              r.next_action ??
              r.status ??
              humanizeLabel(spec.table),
          );
          results.push({
            module: spec.module,
            nav: spec.nav,
            id: String(r.id ?? ''),
            title,
            context,
          });
          if (results.length >= 40) break;
        }
        if (results.length >= 40) break;
      }
      if (!cancelled) setHits(results);
    })();

    return () => {
      cancelled = true;
    };
  }, [query, open]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-20 backdrop-blur-[1px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[70vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[#303949] bg-[#202633] shadow-2xl">
        <div className="flex items-center gap-2.5 border-b border-[#303949] px-4 py-3">
          <Search className="h-4 w-4 text-[#F59E0B]" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search all 11 modules (offline & online)…"
            className="flex-1 bg-transparent text-sm text-[#F1F5F9] placeholder-[#64748B] focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-[#94A3B8] hover:bg-[#272E3E] hover:text-[#F1F5F9]"
            aria-label="Close search"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          {!query.trim() ? (
            <p className="px-3 py-6 text-center text-xs text-[#94A3B8]">
              Type to search Resources, AI Chats, Accounts, Projects, Tracks, Topics, Tasks, Reminders, Activity, Reviews, and Focus Sessions.
            </p>
          ) : hits.length === 0 ? (
            <p className="px-3 py-6 text-center text-xs text-[#94A3B8]">
              No matches found for &ldquo;{query}&rdquo;.
            </p>
          ) : (
            <ul className="space-y-1">
              {hits.map((h) => (
                <li key={`${h.module}-${h.id}`}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelectNav(h.nav);
                      onClose();
                    }}
                    className="flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-[#272E3E]"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#F1F5F9]">{h.title}</p>
                      <p className="truncate text-[11px] text-[#94A3B8]">{h.context}</p>
                    </div>
                    <span className="shrink-0 rounded-full border border-[#303949] bg-[#151922] px-2 py-0.5 text-[10px] font-medium text-[#F59E0B]">
                      {h.module}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
