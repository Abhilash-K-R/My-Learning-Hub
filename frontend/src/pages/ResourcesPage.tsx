import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import {
  BookOpen,
  CheckCircle2,
  Edit2,
  ExternalLink,
  Plus,
  RotateCcw,
  Search,
  Timer,
  Trash2,
} from 'lucide-react';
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
import { ProgressBar } from '../components/ui/ProgressBar.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import {
  createLocalRecord,
  ensureJoinLink,
  removeJoinLink,
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';
import {
  buildResumeUrl,
  formatDateTimeIST,
  parseTimestampToSeconds,
  sanitizeExternalUrl,
} from '../utils/format.ts';

interface ResourcesPageProps {
  onStartFocus: (target: { resourceId: string; title: string }) => void;
}

const RESOURCE_TYPES = [
  'youtube',
  'course',
  'documentation',
  'website',
  'article',
  'pdf',
  'tutorial',
  'other',
];
const RESOURCE_STATUSES = ['not_started', 'in_progress', 'paused', 'completed'];

const EMPTY_FORM = {
  title: '',
  url: '',
  resource_type: 'youtube',
  category: '',
  creator_platform: '',
  status: 'in_progress',
  progress_percent: 0,
  resume_point: '',
  next_action: '',
  notes: '',
  track_id: '',
  project_id: '',
  account_id: '',
};

export function ResourcesPage({ onStartFocus }: ResourcesPageProps) {
  const { notify } = useToast();
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const bundle = useLiveQuery(async () => {
    const [resources, tracks, projects, accounts, trackResLinks, projResLinks, resAccLinks] =
      await Promise.all([
        db.learning_resources.toArray(),
        db.learning_tracks.toArray(),
        db.projects.toArray(),
        db.accounts.toArray(),
        db.track_resources.toArray(),
        db.project_resources.toArray(),
        db.resource_accounts.toArray(),
      ]);
    return {
      resources: resources.filter((r) => !r.deleted_at),
      tracks: tracks.filter((t) => !t.deleted_at),
      projects: projects.filter((p) => !p.deleted_at),
      accounts: accounts.filter((a) => !a.deleted_at),
      trackResLinks: trackResLinks.filter((l) => !l.deleted_at),
      projResLinks: projResLinks.filter((l) => !l.deleted_at),
      resAccLinks: resAccLinks.filter((l) => !l.deleted_at),
    };
  }, []);

  const filtered = useMemo(() => {
    const rows = bundle?.resources ?? [];
    const q = search.trim().toLowerCase();
    return rows
      .filter((r) => {
        if (typeFilter !== 'all' && r.resource_type !== typeFilter) return false;
        if (statusFilter !== 'all' && r.status !== statusFilter) return false;
        if (!q) return true;
        return [r.title, r.category, r.creator_platform, r.resume_point, r.notes, r.next_action]
          .some((v) => String(v ?? '').toLowerCase().includes(q));
      })
      .sort((a, b) =>
        String(b.last_studied_at ?? b.updated_at ?? '').localeCompare(
          String(a.last_studied_at ?? a.updated_at ?? ''),
        ),
      );
  }, [bundle, search, typeFilter, statusFilter]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (r: LocalEntityBase) => {
    const trLink = bundle?.trackResLinks.find((l) => l.resource_id === r.id);
    const prLink = bundle?.projResLinks.find((l) => l.resource_id === r.id);
    const acLink = bundle?.resAccLinks.find((l) => l.resource_id === r.id);
    setEditing(r);
    setForm({
      title: String(r.title ?? ''),
      url: String(r.url ?? ''),
      resource_type: String(r.resource_type ?? 'other'),
      category: String(r.category ?? ''),
      creator_platform: String(r.creator_platform ?? ''),
      status: String(r.status ?? 'not_started'),
      progress_percent: Number(r.progress_percent ?? 0),
      resume_point: String(r.resume_point ?? ''),
      next_action: String(r.next_action ?? ''),
      notes: String(r.notes ?? ''),
      track_id: String(trLink?.track_id ?? ''),
      project_id: String(prLink?.project_id ?? ''),
      account_id: String(acLink?.account_id ?? ''),
    });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!form.title.trim()) {
      setFormError('Title is required.');
      return;
    }
    const cleanUrl = form.url.trim() ? sanitizeExternalUrl(form.url) : null;
    if (form.url.trim() && !cleanUrl) {
      setFormError('URL must start with http:// or https://.');
      return;
    }
    const resumeSeconds = parseTimestampToSeconds(form.resume_point);
    const now = new Date().toISOString();
    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      url: cleanUrl,
      resource_type: form.resource_type,
      category: form.category.trim() || null,
      creator_platform: form.creator_platform.trim() || null,
      status: form.progress_percent === 100 ? 'completed' : form.status,
      progress_percent: Math.max(0, Math.min(100, Number(form.progress_percent) || 0)),
      resume_point: form.resume_point.trim() || null,
      resume_seconds: resumeSeconds,
      next_action: form.next_action.trim() || null,
      notes: form.notes.trim() || null,
      last_studied_at: now,
      completed_at: form.status === 'completed' || form.progress_percent === 100 ? now : null,
    };

    try {
      let resourceId: string;
      if (editing) {
        await updateLocalRecord('learning_resources', editing, payload);
        resourceId = editing.id;
        notify('Resource updated (saved locally & syncing).');
      } else {
        resourceId = await createLocalRecord('learning_resources', payload);
        notify('Resource added (saved locally & syncing).');
      }
      const prevTrack = bundle?.trackResLinks.find((l) => l.resource_id === resourceId);
      if (prevTrack && prevTrack.track_id !== form.track_id) {
        await removeJoinLink('track_resources', prevTrack);
      }
      if (form.track_id) {
        await ensureJoinLink('track_resources', { track_id: form.track_id, resource_id: resourceId });
      }
      const prevProj = bundle?.projResLinks.find((l) => l.resource_id === resourceId);
      if (prevProj && prevProj.project_id !== form.project_id) {
        await removeJoinLink('project_resources', prevProj);
      }
      if (form.project_id) {
        await ensureJoinLink('project_resources', {
          project_id: form.project_id,
          resource_id: resourceId,
        });
      }
      const prevAcc = bundle?.resAccLinks.find((l) => l.resource_id === resourceId);
      if (prevAcc && prevAcc.account_id !== form.account_id) {
        await removeJoinLink('resource_accounts', prevAcc);
      }
      if (form.account_id) {
        await ensureJoinLink('resource_accounts', {
          resource_id: resourceId,
          account_id: form.account_id,
        });
      }
      setModalOpen(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save resource.');
    }
  };

  const handleComplete = async (r: LocalEntityBase) => {
    const now = new Date().toISOString();
    await updateLocalRecord('learning_resources', r, {
      status: 'completed',
      progress_percent: 100,
      completed_at: now,
      last_studied_at: now,
    });
    notify('Marked completed.');
  };

  const handleReopen = async (r: LocalEntityBase) => {
    await updateLocalRecord('learning_resources', r, {
      status: 'in_progress',
      completed_at: null,
      last_studied_at: new Date().toISOString(),
    });
    notify('Resource reopened for further study.');
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Learning Resources</h1>
          <p className="text-xs text-[#94A3B8]">
            Track courses, YouTube tutorials, docs, manual progress, and exact resume timestamps.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> Add Resource
        </button>
      </div>

      {/* Filters */}
      <div className="grid gap-2.5 sm:grid-cols-4">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
          <input
            type="text"
            placeholder="Search title, category, platform, notes…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClass} pl-9`}
          />
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className={selectClass}
        >
          <option value="all">All Types</option>
          {RESOURCE_TYPES.map((t) => (
            <option key={t} value={t}>
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={selectClass}
        >
          <option value="all">All Statuses</option>
          {RESOURCE_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
            </option>
          ))}
        </select>
      </div>

      {/* List */}
      {filtered.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No learning resources found"
          description="Save a YouTube tutorial, course, article, or documentation link to remember exactly where you paused."
          actionLabel="Add first resource"
          onAction={openCreate}
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {filtered.map((r) => {
            const resumeUrl = buildResumeUrl(
              r.url as string | null,
              r.resume_point as string | null,
              r.resume_seconds as number | null,
            );
            const completed = r.status === 'completed';
            return (
              <div key={r.id} className={`${cardClass} flex flex-col justify-between gap-3`}>
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-[#F1F5F9]">
                        {String(r.title ?? '')}
                      </h3>
                      <p className="mt-0.5 text-[11px] text-[#94A3B8]">
                        {[r.resource_type, r.creator_platform, r.category]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <StatusBadge value={String(r.status ?? '')} />
                      {r.sync_status === 'pending' && <StatusBadge value="pending" label="Unsynced" />}
                    </div>
                  </div>

                  <ProgressBar percent={Number(r.progress_percent ?? 0)} showLabel />

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#94A3B8]">
                    {Boolean(r.resume_point) && (
                      <span>
                        Resume:{' '}
                        <code className="rounded bg-[#151922] px-1.5 py-0.5 font-mono text-[#F59E0B]">
                          {String(r.resume_point)}
                        </code>
                      </span>
                    )}
                    <span>Last studied: {formatDateTimeIST(r.last_studied_at as string | null)}</span>
                  </div>
                  {Boolean(r.next_action) && (
                    <p className="rounded-lg bg-[#151922] px-2.5 py-1.5 text-xs text-[#CBD5E1]">
                      Next: {String(r.next_action)}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5 border-t border-[#303949] pt-2.5">
                  {resumeUrl && (
                    <a
                      href={resumeUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={btnSecondary}
                    >
                      Open <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={() => onStartFocus({ resourceId: r.id, title: String(r.title ?? '') })}
                    className={btnSecondary}
                  >
                    <Timer className="h-3 w-3 text-[#F59E0B]" /> Focus
                  </button>
                  {completed ? (
                    <button type="button" onClick={() => void handleReopen(r)} className={btnSecondary}>
                      <RotateCcw className="h-3 w-3" /> Reopen
                    </button>
                  ) : (
                    <button type="button" onClick={() => void handleComplete(r)} className={btnSecondary}>
                      <CheckCircle2 className="h-3 w-3 text-[#10B981]" /> Complete
                    </button>
                  )}
                  <button type="button" onClick={() => openEdit(r)} className={btnSecondary}>
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button type="button" onClick={() => setDeleting(r)} className={btnDanger}>
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add/Edit Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Learning Resource' : 'Add Learning Resource'}
      >
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          {formError && (
            <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]">
              {formError}
            </div>
          )}
          <div>
            <label className={labelClass}>Title *</label>
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. FastAPI Full Course — freeCodeCamp"
              className={inputClass}
              required
            />
          </div>
          <div>
            <label className={labelClass}>URL</label>
            <input
              type="url"
              value={form.url}
              onChange={(e) => setForm({ ...form, url: e.target.value })}
              placeholder="https://youtube.com/watch?v=..."
              className={inputClass}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Type</label>
              <select
                value={form.resource_type}
                onChange={(e) => setForm({ ...form, resource_type: e.target.value })}
                className={selectClass}
              >
                {RESOURCE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t.charAt(0).toUpperCase() + t.slice(1)}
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
                {RESOURCE_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Category</label>
              <input
                type="text"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                placeholder="e.g. Backend, DSA, React"
                className={inputClass}
              />
            </div>
            <div>
              <label className={labelClass}>Creator / Platform</label>
              <input
                type="text"
                value={form.creator_platform}
                onChange={(e) => setForm({ ...form, creator_platform: e.target.value })}
                placeholder="e.g. YouTube, Udemy, Official Docs"
                className={inputClass}
              />
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Manual Progress: {form.progress_percent}%</label>
              <input
                type="range"
                min={0}
                max={100}
                value={form.progress_percent}
                onChange={(e) => setForm({ ...form, progress_percent: Number(e.target.value) })}
                className="mt-2 w-full accent-[#F59E0B]"
              />
            </div>
            <div>
              <label className={labelClass}>Exact Resume Point</label>
              <input
                type="text"
                value={form.resume_point}
                onChange={(e) => setForm({ ...form, resume_point: e.target.value })}
                placeholder="e.g. 01:25:30 or Module 4"
                className={inputClass}
              />
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className={labelClass}>Link Track</label>
              <select
                value={form.track_id}
                onChange={(e) => setForm({ ...form, track_id: e.target.value })}
                className={selectClass}
              >
                <option value="">None</option>
                {(bundle?.tracks ?? []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {String(t.title ?? '')}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Link Project</label>
              <select
                value={form.project_id}
                onChange={(e) => setForm({ ...form, project_id: e.target.value })}
                className={selectClass}
              >
                <option value="">None</option>
                {(bundle?.projects ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {String(p.title ?? '')}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Link Account</label>
              <select
                value={form.account_id}
                onChange={(e) => setForm({ ...form, account_id: e.target.value })}
                className={selectClass}
              >
                <option value="">None</option>
                {(bundle?.accounts ?? []).map((a) => (
                  <option key={a.id} value={a.id}>
                    {String(a.service_name ?? '')} ({String(a.registered_email ?? '')})
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className={labelClass}>Next Action</label>
            <input
              type="text"
              value={form.next_action}
              onChange={(e) => setForm({ ...form, next_action: e.target.value })}
              placeholder="e.g. Finish JWT auth section"
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Notes</label>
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
              {editing ? 'Save Changes' : 'Create Resource'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move resource to Recycle Bin?"
        description={`"${String(deleting?.title ?? '')}" will be moved to the Recycle Bin. Linked tracks and projects will remain untouched.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('learning_resources', deleting);
            notify('Moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
