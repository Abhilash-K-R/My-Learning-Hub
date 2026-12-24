import { useEffect, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { CheckCircle2, Pause, Play, Timer } from 'lucide-react';
import {
  btnPrimary,
  btnSecondary,
  cardClass,
  inputClass,
  labelClass,
  selectClass,
} from '../components/ui/FormFields.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import { createLocalRecord, updateLocalRecord } from '../sync/offlineHelpers.ts';
import { formatDateTimeIST, formatSecondsToHms } from '../utils/format.ts';

interface FocusModePageProps {
  preset?: { resourceId?: string; taskId?: string; title?: string } | null;
  onClearPreset?: () => void;
}

export function FocusModePage({ preset, onClearPreset }: FocusModePageProps) {
  const { notify } = useToast();
  const [objective, setObjective] = useState(preset?.title ? `Study: ${preset.title}` : '');
  const [resourceId, setResourceId] = useState(preset?.resourceId ?? '');
  const [taskId, setTaskId] = useState(preset?.taskId ?? '');
  const [notes, setNotes] = useState('');
  const [tick, setTick] = useState(() => Date.now());

  useEffect(() => {
    if (preset) {
      if (preset.title) setObjective(`Study: ${preset.title}`);
      setResourceId(preset.resourceId ?? '');
      setTaskId(preset.taskId ?? '');
      onClearPreset?.();
    }
  }, [preset, onClearPreset]);

  const bundle = useLiveQuery(async () => {
    const [sessions, resources, tasks] = await Promise.all([
      db.focus_sessions.toArray(),
      db.learning_resources.toArray(),
      db.tasks.toArray(),
    ]);
    const active = sessions.filter((s) => !s.deleted_at);
    const current = active.find((s) => s.status === 'running' || s.status === 'paused') ?? null;
    const history = active
      .filter((s) => s.status === 'completed' || s.status === 'abandoned')
      .sort((a, b) => String(b.started_at ?? '').localeCompare(String(a.started_at ?? '')))
      .slice(0, 10);
    return {
      current,
      history,
      resources: resources.filter((r) => !r.deleted_at),
      tasks: tasks.filter((t) => !t.deleted_at),
    };
  }, []);

  const current = bundle?.current ?? null;

  useEffect(() => {
    if (current?.status !== 'running') return;
    const id = window.setInterval(() => setTick(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [current?.status]);

  const computeElapsedSeconds = (s: LocalEntityBase | null): number => {
    if (!s) return 0;
    const base = Number(s.elapsed_seconds ?? 0);
    if (s.status === 'running' && s.active_segment_started_at) {
      const started = new Date(String(s.active_segment_started_at)).getTime();
      return base + Math.max(0, Math.floor((tick - started) / 1000));
    }
    return base;
  };

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!objective.trim()) return;
    const now = new Date().toISOString();
    await createLocalRecord('focus_sessions', {
      objective: objective.trim(),
      resource_id: resourceId || null,
      task_id: taskId || null,
      status: 'running',
      started_at: now,
      active_segment_started_at: now,
      elapsed_seconds: 0,
      session_notes: notes.trim() || null,
    });
    setObjective('');
    setNotes('');
    notify('Focus session started! Timer persists across reloads.');
  };

  const handlePause = async (s: LocalEntityBase) => {
    const elapsed = computeElapsedSeconds(s);
    await updateLocalRecord('focus_sessions', s, {
      status: 'paused',
      elapsed_seconds: elapsed,
      active_segment_started_at: null,
    });
    notify('Focus session paused.');
  };

  const handleResume = async (s: LocalEntityBase) => {
    await updateLocalRecord('focus_sessions', s, {
      status: 'running',
      active_segment_started_at: new Date().toISOString(),
    });
    notify('Focus session resumed.');
  };

  const handleComplete = async (s: LocalEntityBase) => {
    const elapsed = computeElapsedSeconds(s);
    await updateLocalRecord('focus_sessions', s, {
      status: 'completed',
      elapsed_seconds: elapsed,
      active_segment_started_at: null,
      ended_at: new Date().toISOString(),
      session_notes: notes.trim() || s.session_notes || null,
    });
    setNotes('');
    notify(`Completed focus session (${formatSecondsToHms(elapsed)}).`);
  };

  const elapsedSeconds = computeElapsedSeconds(current);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Focus Mode</h1>
        <p className="text-xs text-[#94A3B8]">
          Distraction-free study timer persisted locally in IndexedDB so reloads and offline work never lose elapsed time.
        </p>
      </div>

      {current ? (
        <div className={`${cardClass} flex flex-col items-center space-y-5 py-8 text-center`}>
          <StatusBadge value={String(current.status ?? 'running')} />
          <div className="space-y-1">
            <h2 className="text-lg font-semibold text-[#F1F5F9]">
              {String(current.objective ?? '')}
            </h2>
            <p className="text-xs text-[#94A3B8]">
              Started {formatDateTimeIST(current.started_at as string | null)}
            </p>
          </div>
          <div className="font-mono text-5xl font-bold tracking-wider text-[#F59E0B] sm:text-6xl">
            {formatSecondsToHms(elapsedSeconds)}
          </div>
          <div className="w-full max-w-md text-left">
            <label className={labelClass}>Session Notes</label>
            <textarea
              rows={2}
              value={notes || String(current.session_notes ?? '')}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Capture key takeaways or where to continue next…"
              className={inputClass}
            />
          </div>
          <div className="flex flex-wrap justify-center gap-2.5">
            {current.status === 'running' ? (
              <button type="button" onClick={() => void handlePause(current)} className={btnSecondary}>
                <Pause className="h-4 w-4" /> Pause
              </button>
            ) : (
              <button type="button" onClick={() => void handleResume(current)} className={btnPrimary}>
                <Play className="h-4 w-4" /> Resume
              </button>
            )}
            <button type="button" onClick={() => void handleComplete(current)} className={btnPrimary}>
              <CheckCircle2 className="h-4 w-4" /> Complete & Save
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={(e) => void handleStart(e)} className={`${cardClass} space-y-4`}>
          <div className="flex items-center gap-2">
            <Timer className="h-5 w-5 text-[#F59E0B]" />
            <h2 className="text-sm font-semibold">Start a New Focus Session</h2>
          </div>
          <div>
            <label className={labelClass}>Study Objective *</label>
            <input
              type="text"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              placeholder="e.g. Finish FastAPI Dependency Injection chapter"
              className={inputClass}
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Link Learning Resource</label>
              <select
                value={resourceId}
                onChange={(e) => setResourceId(e.target.value)}
                className={selectClass}
              >
                <option value="">None</option>
                {(bundle?.resources ?? []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {String(r.title ?? '')}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Link Task</label>
              <select
                value={taskId}
                onChange={(e) => setTaskId(e.target.value)}
                className={selectClass}
              >
                <option value="">None</option>
                {(bundle?.tasks ?? []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {String(t.title ?? '')}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <button type="submit" className={btnPrimary}>
              <Play className="h-3.5 w-3.5" /> Start Focus Timer
            </button>
          </div>
        </form>
      )}

      {/* Session History */}
      <div className={cardClass}>
        <h2 className="mb-3 text-sm font-semibold">Recent Focus Sessions</h2>
        {!bundle || bundle.history.length === 0 ? (
          <p className="py-4 text-center text-xs text-[#94A3B8]">
            Completed focus sessions will appear here.
          </p>
        ) : (
          <ul className="divide-y divide-[#303949]">
            {bundle.history.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                <div className="min-w-0">
                  <p className="truncate font-medium text-[#F1F5F9]">{String(s.objective ?? '')}</p>
                  <p className="text-[11px] text-[#94A3B8]">
                    {formatDateTimeIST(s.started_at as string | null)}
                    {s.session_notes ? ` · ${String(s.session_notes)}` : ''}
                  </p>
                </div>
                <code className="shrink-0 font-mono text-[#F59E0B]">
                  {formatSecondsToHms(Number(s.elapsed_seconds ?? 0))}
                </code>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
