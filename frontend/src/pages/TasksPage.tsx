import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { Check, CheckSquare, Edit2, Plus, Search, Timer, Trash2 } from 'lucide-react';
import { ConfirmDialog } from '../components/ui/ConfirmDialog.tsx';
import { EmptyState } from '../components/ui/EmptyState.tsx';
import {
  btnDanger,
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
import { type LocalEntityBase, db } from '../database/db.ts';
import {
  createLocalRecord,
  ensureJoinLink,
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';
import {
  formatDateTimeIST,
  fromDateTimeLocalInput,
  isOverdue,
  isTodayLocal,
  toDateTimeLocalInput,
} from '../utils/format.ts';

interface TasksPageProps {
  onStartFocus: (target: { taskId: string; title: string }) => void;
}

const PRIORITIES = ['low', 'medium', 'high', 'urgent'];
const STATUSES = ['todo', 'in_progress', 'done', 'cancelled'];
const FILTERS = ['all', 'today', 'overdue', 'pending', 'done'] as const;

const EMPTY_FORM = {
  title: '',
  description: '',
  priority: 'medium',
  status: 'todo',
  due_at: '',
  notes: '',
  link_type: '' as '' | 'resource_id' | 'project_id' | 'track_id' | 'conversation_id',
  link_id: '',
};

export function TasksPage({ onStartFocus }: TasksPageProps) {
  const { notify } = useToast();
  const [search, setSearch] = useState('');
  const [tab, setTab] = useState<(typeof FILTERS)[number]>('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);

  const bundle = useLiveQuery(async () => {
    const [tasks, resources, projects, tracks, conversations, taskLinks] = await Promise.all([
      db.tasks.toArray(),
      db.learning_resources.toArray(),
      db.projects.toArray(),
      db.learning_tracks.toArray(),
      db.ai_conversations.toArray(),
      db.task_links.toArray(),
    ]);
    return {
      tasks: tasks.filter((t) => !t.deleted_at),
      resources: resources.filter((r) => !r.deleted_at),
      projects: projects.filter((p) => !p.deleted_at),
      tracks: tracks.filter((t) => !t.deleted_at),
      conversations: conversations.filter((c) => !c.deleted_at),
      taskLinks: taskLinks.filter((l) => !l.deleted_at),
    };
  }, []);

  const filtered = useMemo(() => {
    const rows = bundle?.tasks ?? [];
    const q = search.trim().toLowerCase();
    return rows
      .filter((t) => {
        const status = String(t.status ?? 'todo');
        const due = t.due_at as string | null;
        if (tab === 'today' && !isTodayLocal(due)) return false;
        if (tab === 'overdue' && !isOverdue(due, status)) return false;
        if (tab === 'pending' && status !== 'todo' && status !== 'in_progress') return false;
        if (tab === 'done' && status !== 'done') return false;
        if (!q) return true;
        return [t.title, t.description, t.notes].some((v) => String(v ?? '').toLowerCase().includes(q));
      })
      .sort((a, b) => {
        const doneA = a.status === 'done' ? 1 : 0;
        const doneB = b.status === 'done' ? 1 : 0;
        if (doneA !== doneB) return doneA - doneB;
        return String(a.due_at ?? '9999').localeCompare(String(b.due_at ?? '9999'));
      });
  }, [bundle, search, tab]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setModalOpen(true);
  };

  const openEdit = (t: LocalEntityBase) => {
    setEditing(t);
    setForm({
      title: String(t.title ?? ''),
      description: String(t.description ?? ''),
      priority: String(t.priority ?? 'medium'),
      status: String(t.status ?? 'todo'),
      due_at: toDateTimeLocalInput(t.due_at as string | null),
      notes: String(t.notes ?? ''),
      link_type: '',
      link_id: '',
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    const now = new Date().toISOString();
    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      description: form.description.trim() || null,
      priority: form.priority,
      status: form.status,
      due_at: fromDateTimeLocalInput(form.due_at),
      notes: form.notes.trim() || null,
      completed_at: form.status === 'done' ? now : null,
    };

    let taskId: string;
    if (editing) {
      await updateLocalRecord('tasks', editing, payload);
      taskId = editing.id;
      notify('Task updated.');
    } else {
      taskId = await createLocalRecord('tasks', payload);
      notify('Task created.');
    }

    if (form.link_type && form.link_id) {
      await ensureJoinLink('task_links', { task_id: taskId, [form.link_type]: form.link_id });
    }
    setModalOpen(false);
  };

  const toggleDone = async (t: LocalEntityBase) => {
    const isDone = t.status === 'done';
    await updateLocalRecord('tasks', t, {
      status: isDone ? 'todo' : 'done',
      completed_at: isDone ? null : new Date().toISOString(),
    });
    notify(isDone ? 'Task reopened.' : 'Task completed!');
  };

  const linkOptions = useMemo(() => {
    if (!bundle) return [];
    if (form.link_type === 'resource_id') return bundle.resources;
    if (form.link_type === 'project_id') return bundle.projects;
    if (form.link_type === 'track_id') return bundle.tracks;
    if (form.link_type === 'conversation_id') return bundle.conversations;
    return [];
  }, [bundle, form.link_type]);

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Daily Tasks</h1>
          <p className="text-xs text-[#94A3B8]">
            Manage priorities, due dates, and connect tasks to resources, tracks, projects, or AI chats.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> New Task
        </button>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setTab(f)}
              className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
                tab === f
                  ? 'border-[#F59E0B] bg-[#F59E0B]/15 text-[#F59E0B]'
                  : 'border-[#303949] bg-[#202633] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              {f}
            </button>
          ))}
        </div>
        <div className="relative flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
          <input
            type="text"
            placeholder="Search tasks…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClass} pl-9`}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={CheckSquare}
          title="No tasks match this view"
          description="Add your next study goal, coding task, or placement prep item."
          actionLabel="Create task"
          onAction={openCreate}
        />
      ) : (
        <div className="space-y-2">
          {filtered.map((t) => {
            const done = t.status === 'done';
            const overdue = isOverdue(t.due_at as string | null, String(t.status ?? ''));
            const linksCount = (bundle?.taskLinks ?? []).filter((l) => l.task_id === t.id).length;
            return (
              <div
                key={t.id}
                className={`${cardClass} flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between`}
              >
                <div className="flex min-w-0 items-start gap-3">
                  <button
                    type="button"
                    onClick={() => void toggleDone(t)}
                    aria-label={done ? 'Mark incomplete' : 'Mark complete'}
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border transition-colors ${
                      done
                        ? 'border-[#10B981] bg-[#10B981] text-[#151922]'
                        : 'border-[#64748B] hover:border-[#F59E0B]'
                    }`}
                  >
                    {done && <Check className="h-3.5 w-3.5" />}
                  </button>
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`text-sm font-medium ${done ? 'text-[#94A3B8] line-through' : 'text-[#F1F5F9]'}`}
                      >
                        {String(t.title ?? '')}
                      </span>
                      <StatusBadge value={String(t.priority ?? 'medium')} />
                      <StatusBadge value={String(t.status ?? 'todo')} />
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#94A3B8]">
                      <span className={overdue ? 'font-medium text-[#FCA5A5]' : ''}>
                        {t.due_at ? `Due ${formatDateTimeIST(String(t.due_at))}` : 'No due date'}
                      </span>
                      {linksCount > 0 && <span>· {linksCount} link(s)</span>}
                    </div>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => onStartFocus({ taskId: t.id, title: String(t.title ?? '') })}
                    className={btnSecondary}
                  >
                    <Timer className="h-3 w-3 text-[#F59E0B]" /> Focus
                  </button>
                  <button type="button" onClick={() => openEdit(t)} className={btnSecondary}>
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button type="button" onClick={() => setDeleting(t)} className={btnDanger}>
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Task' : 'Create Task'}
      >
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          <div>
            <label className={labelClass}>Title *</label>
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className={inputClass}
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className={labelClass}>Priority</label>
              <select
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
                className={selectClass}
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p.charAt(0).toUpperCase() + p.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Status</label>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className={selectClass}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Due Date</label>
              <input
                type="datetime-local"
                value={form.due_at}
                onChange={(e) => setForm({ ...form, due_at: e.target.value })}
                className={inputClass}
              />
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Connect To</label>
              <select
                value={form.link_type}
                onChange={(e) =>
                  setForm({
                    ...form,
                    link_type: e.target.value as typeof EMPTY_FORM.link_type,
                    link_id: '',
                  })
                }
                className={selectClass}
              >
                <option value="">None</option>
                <option value="resource_id">Learning Resource</option>
                <option value="project_id">Project</option>
                <option value="track_id">Learning Track</option>
                <option value="conversation_id">AI Conversation</option>
              </select>
            </div>
            <div>
              <label className={labelClass}>Select Record</label>
              <select
                value={form.link_id}
                disabled={!form.link_type}
                onChange={(e) => setForm({ ...form, link_id: e.target.value })}
                className={selectClass}
              >
                <option value="">Choose…</option>
                {linkOptions.map((item) => (
                  <option key={item.id} value={item.id}>
                    {String(item.title ?? '')}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className={labelClass}>Description / Notes</label>
            <textarea
              rows={3}
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" className={btnPrimary}>
              {editing ? 'Save Task' : 'Create Task'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move task to Recycle Bin?"
        description={`"${String(deleting?.title ?? '')}" will move to the Recycle Bin.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('tasks', deleting);
            notify('Task moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
