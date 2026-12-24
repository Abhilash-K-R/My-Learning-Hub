import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { Activity, Plus } from 'lucide-react';
import { EmptyState } from '../components/ui/EmptyState.tsx';
import {
  btnPrimary,
  btnSecondary,
  cardClass,
  inputClass,
  labelClass,
  selectClass,
} from '../components/ui/FormFields.tsx';
import { Modal } from '../components/ui/Modal.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { db } from '../database/db.ts';
import { apiFetch } from '../services/auth.ts';
import { runSyncCycle } from '../sync/syncEngine.ts';
import { formatDateIST, formatDateTimeIST, formatDurationLabel } from '../utils/format.ts';

export function ActivityPage() {
  const { notify } = useToast();
  const [entityFilter, setEntityFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [summary, setSummary] = useState('');
  const [studyMinutes, setStudyMinutes] = useState(30);
  const [busy, setBusy] = useState(false);

  const logs = useLiveQuery(
    () => db.activity_logs.toArray(),
    [],
    [],
  );

  const filtered = useMemo(() => {
    return [...logs]
      .filter((l) => entityFilter === 'all' || String(l.entity_type ?? '') === entityFilter)
      .sort((a, b) => String(b.occurred_at ?? '').localeCompare(String(a.occurred_at ?? '')));
  }, [logs, entityFilter]);

  const grouped = useMemo(() => {
    const map = new Map<string, typeof filtered>();
    for (const item of filtered) {
      const day = formatDateIST(item.occurred_at as string | null);
      const list = map.get(day) ?? [];
      list.push(item);
      map.set(day, list);
    }
    return [...map.entries()];
  }, [filtered]);

  const handleLogStudy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!summary.trim()) return;
    setBusy(true);
    try {
      const now = new Date().toISOString();
      if (navigator.onLine) {
        const created = await apiFetch<Record<string, unknown> & { id: string }>('/activity', {
          method: 'POST',
          body: JSON.stringify({
            action_type: 'manual_study_log',
            entity_type: 'study',
            summary: summary.trim(),
            study_minutes: Math.max(0, Number(studyMinutes) || 0),
            occurred_at: now,
          }),
        });
        await db.activity_logs.put(created);
        void runSyncCycle();
        notify('Study log recorded.');
      } else {
        notify('Reconnect to append permanent Activity Timeline logs.', 'info');
        return;
      }
      setSummary('');
      setStudyMinutes(30);
      setModalOpen(false);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Unable to save activity log.', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Activity Timeline</h1>
          <p className="text-xs text-[#94A3B8]">
            Immutable append-only history of your learning progress, completions, and study sessions.
          </p>
        </div>
        <button type="button" onClick={() => setModalOpen(true)} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> Log Study Session
        </button>
      </div>

      <div className="flex items-center gap-3">
        <select
          value={entityFilter}
          onChange={(e) => setEntityFilter(e.target.value)}
          className={`${selectClass} max-w-xs`}
        >
          <option value="all">All Event Types</option>
          <option value="resource">Resources</option>
          <option value="task">Tasks</option>
          <option value="project">Projects</option>
          <option value="focus_session">Focus Sessions</option>
          <option value="study">Manual Study Logs</option>
        </select>
      </div>

      {grouped.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No activity logged yet"
          description="Your real study actions, focus completions, and manual study logs will appear chronologically here."
          actionLabel="Log first study session"
          onAction={() => setModalOpen(true)}
        />
      ) : (
        <div className="space-y-5">
          {grouped.map(([day, items]) => (
            <div key={day} className="space-y-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                {day}
              </h2>
              <div className={`${cardClass} divide-y divide-[#303949] p-0`}>
                {items.map((a) => (
                  <div
                    key={a.id}
                    className="flex flex-col justify-between gap-2 px-4 py-3 sm:flex-row sm:items-center"
                  >
                    <div className="space-y-1">
                      <p className="text-sm text-[#F1F5F9]">{String(a.summary ?? '')}</p>
                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]">
                        <StatusBadge value={String(a.action_type ?? 'logged')} />
                        {Number(a.study_minutes ?? 0) > 0 && (
                          <span className="font-mono text-[#F59E0B]">
                            {formatDurationLabel(Number(a.study_minutes))}
                          </span>
                        )}
                      </div>
                    </div>
                    <span className="shrink-0 text-[11px] text-[#94A3B8]">
                      {formatDateTimeIST(String(a.occurred_at ?? ''))}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Log Study Session">
        <form onSubmit={(e) => void handleLogStudy(e)} className="space-y-3">
          <div>
            <label className={labelClass}>What did you study or accomplish? *</label>
            <input
              type="text"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="e.g. Practiced binary trees and solved 4 LeetCode mediums"
              className={inputClass}
              required
            />
          </div>
          <div>
            <label className={labelClass}>Duration (minutes)</label>
            <input
              type="number"
              min={0}
              value={studyMinutes}
              onChange={(e) => setStudyMinutes(Number(e.target.value) || 0)}
              className={inputClass}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" disabled={busy} className={btnPrimary}>
              Save Log
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
