import { useCallback, useEffect, useState } from 'react';
import { CalendarCheck, CheckCircle2, RefreshCw } from 'lucide-react';
import {
  btnPrimary,
  btnSecondary,
  cardClass,
  inputClass,
  labelClass,
} from '../components/ui/FormFields.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import { apiFetch } from '../services/auth.ts';
import { updateLocalRecord } from '../sync/offlineHelpers.ts';
import { formatDateIST, formatDurationLabel } from '../utils/format.ts';

interface ReviewRecord {
  id: string;
  week_start_date: string;
  week_end_date: string;
  metrics_snapshot: Record<string, number>;
  suggested_next_actions: Array<{ type: string; entity_id: string; title: string }>;
  wins_notes: string | null;
  blockers_notes: string | null;
  next_week_focus: string | null;
  status: 'draft' | 'reviewed';
  version: number;
}

export function WeeklyReviewPage() {
  const { notify } = useToast();
  const [review, setReview] = useState<ReviewRecord | null>(null);
  const [history, setHistory] = useState<ReviewRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [wins, setWins] = useState('');
  const [blockers, setBlockers] = useState('');
  const [focus, setFocus] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [current, all] = await Promise.all([
        apiFetch<ReviewRecord>('/weekly-reviews/current'),
        apiFetch<ReviewRecord[]>('/weekly-reviews'),
      ]);
      setReview(current);
      setWins(current.wins_notes ?? '');
      setBlockers(current.blockers_notes ?? '');
      setFocus(current.next_week_focus ?? '');
      setHistory(all.filter((r) => r.id !== current.id));
      // Mirror into Dexie so offline reflection edits work seamlessly.
      await db.weekly_reviews.put({ ...(current as unknown as LocalEntityBase), sync_status: 'synced' });
      for (const h of all) {
        await db.weekly_reviews.put({ ...(h as unknown as LocalEntityBase), sync_status: 'synced' });
      }
    } catch {
      const localAll = (await db.weekly_reviews.toArray())
        .filter((r) => !r.deleted_at)
        .sort((a, b) => String(b.week_start_date ?? '').localeCompare(String(a.week_start_date ?? '')));
      if (localAll.length > 0) {
        const current = localAll[0] as unknown as ReviewRecord;
        setReview(current);
        setWins(current.wins_notes ?? '');
        setBlockers(current.blockers_notes ?? '');
        setFocus(current.next_week_focus ?? '');
        setHistory(localAll.slice(1) as unknown as ReviewRecord[]);
        notify('Showing cached Weekly Review offline. Edits will sync when back online.', 'info');
      } else {
        notify('Weekly Review metrics require a live backend connection the first time.', 'info');
      }
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (nextStatus?: 'draft' | 'reviewed') => {
    if (!review) return;
    setSaving(true);
    try {
      const patch = {
        wins_notes: wins.trim() || null,
        blockers_notes: blockers.trim() || null,
        next_week_focus: focus.trim() || null,
        status: nextStatus ?? review.status,
      };
      const existing = await db.weekly_reviews.get(review.id);
      if (existing) {
        await updateLocalRecord('weekly_reviews', existing, patch);
        setReview({ ...review, ...patch });
        notify(
          nextStatus === 'reviewed'
            ? 'Weekly review marked reviewed (saved locally & syncing).'
            : 'Reflection saved (syncing when online).',
        );
      } else {
        const updated = await apiFetch<ReviewRecord>(`/weekly-reviews/${review.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ ...patch, base_version: review.version }),
        });
        setReview(updated);
        notify(nextStatus === 'reviewed' ? 'Weekly review marked reviewed!' : 'Reflection saved.');
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Unable to save review.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const m = review?.metrics_snapshot ?? {};

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Weekly Review</h1>
          <p className="text-xs text-[#94A3B8]">
            Factual Sunday summary computed strictly from your real study logs, tasks, and resources.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className={btnSecondary}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Metrics
        </button>
      </div>

      {loading ? (
        <div className={`${cardClass} py-12 text-center text-xs text-[#94A3B8]`}>
          Computing factual weekly metrics…
        </div>
      ) : !review ? (
        <div className={`${cardClass} py-12 text-center text-xs text-[#94A3B8]`}>
          Reconnect to the backend to compute your current Weekly Review.
        </div>
      ) : (
        <>
          <div className={cardClass}>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CalendarCheck className="h-5 w-5 text-[#F59E0B]" />
                <h2 className="text-sm font-semibold">
                  Week of {formatDateIST(review.week_start_date)} –{' '}
                  {formatDateIST(review.week_end_date)}
                </h2>
              </div>
              <StatusBadge value={review.status} />
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
                <p className="text-[11px] text-[#94A3B8]">Study Time</p>
                <p className="mt-1 font-mono text-xl font-semibold text-[#F59E0B]">
                  {formatDurationLabel(m.study_minutes ?? 0)}
                </p>
              </div>
              <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
                <p className="text-[11px] text-[#94A3B8]">Tasks Completed</p>
                <p className="mt-1 font-mono text-xl font-semibold text-[#10B981]">
                  {m.tasks_completed ?? 0}
                </p>
              </div>
              <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
                <p className="text-[11px] text-[#94A3B8]">Resources Done</p>
                <p className="mt-1 font-mono text-xl font-semibold text-[#F1F5F9]">
                  {m.resources_completed ?? 0}
                </p>
              </div>
              <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
                <p className="text-[11px] text-[#94A3B8]">Active Days</p>
                <p className="mt-1 font-mono text-xl font-semibold text-[#3B82F6]">
                  {m.active_days ?? 0}
                </p>
              </div>
            </div>
          </div>

          {review.suggested_next_actions.length > 0 && (
            <div className={cardClass}>
              <h3 className="mb-2.5 text-sm font-semibold">Suggested Next Actions</h3>
              <ul className="space-y-1.5 text-xs text-[#CBD5E1]">
                {review.suggested_next_actions.map((s) => (
                  <li
                    key={`${s.type}-${s.entity_id}`}
                    className="rounded-lg border border-[#303949] bg-[#151922] px-3 py-2"
                  >
                    {s.title}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className={`${cardClass} space-y-3`}>
            <h3 className="text-sm font-semibold">Weekly Reflection</h3>
            <div>
              <label className={labelClass}>Wins & Accomplishments</label>
              <textarea
                rows={3}
                value={wins}
                onChange={(e) => setWins(e.target.value)}
                className={inputClass}
                placeholder="What went well this week?"
              />
            </div>
            <div>
              <label className={labelClass}>Blockers & Friction</label>
              <textarea
                rows={2}
                value={blockers}
                onChange={(e) => setBlockers(e.target.value)}
                className={inputClass}
                placeholder="What slowed you down or got paused?"
              />
            </div>
            <div>
              <label className={labelClass}>Next Week&apos;s Focus</label>
              <textarea
                rows={2}
                value={focus}
                onChange={(e) => setFocus(e.target.value)}
                className={inputClass}
                placeholder="Pick 2–3 clear priorities for next week."
              />
            </div>
            <div className="flex flex-wrap gap-2 pt-2">
              <button type="button" disabled={saving} onClick={() => void save('draft')} className={btnSecondary}>
                Save Draft
              </button>
              <button type="button" disabled={saving} onClick={() => void save('reviewed')} className={btnPrimary}>
                <CheckCircle2 className="h-3.5 w-3.5" /> Mark Reviewed
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-[#303949] bg-[#202633]/60 px-4 py-3 text-xs text-[#94A3B8]">
            Tip: After finishing your Sunday review, head to <strong className="text-[#F1F5F9]">Backup & Settings</strong> to download a fresh JSON snapshot of your entire workspace.
          </div>

          {history.length > 0 && (
            <div className={cardClass}>
              <h3 className="mb-2 text-sm font-semibold">Past Reviews</h3>
              <ul className="divide-y divide-[#303949]">
                {history.map((h) => (
                  <li key={h.id} className="flex items-center justify-between py-2 text-xs">
                    <span>
                      {formatDateIST(h.week_start_date)} – {formatDateIST(h.week_end_date)}
                    </span>
                    <StatusBadge value={h.status} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}
