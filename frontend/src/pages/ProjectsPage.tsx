import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { Edit2, ExternalLink, FolderKanban, Plus, Search, Trash2 } from 'lucide-react';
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
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';
import { sanitizeExternalUrl } from '../utils/format.ts';

const STATUSES = ['planning', 'in_progress', 'on_hold', 'completed'];

const EMPTY_FORM = {
  title: '',
  description: '',
  technologies: '',
  github_url: '',
  live_url: '',
  status: 'in_progress',
  pending_features: '',
  next_development_task: '',
  notes: '',
};

export function ProjectsPage() {
  const { notify } = useToast();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const bundle = useLiveQuery(async () => {
    const [projects, projRes, projConv, taskLinks] = await Promise.all([
      db.projects.toArray(),
      db.project_resources.toArray(),
      db.project_conversations.toArray(),
      db.task_links.toArray(),
    ]);
    return {
      projects: projects.filter((p) => !p.deleted_at),
      projRes: projRes.filter((l) => !l.deleted_at),
      projConv: projConv.filter((l) => !l.deleted_at),
      taskLinks: taskLinks.filter((l) => !l.deleted_at && l.project_id),
    };
  }, []);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (bundle?.projects ?? []).filter((p) => {
      if (statusFilter !== 'all' && p.status !== statusFilter) return false;
      if (!q) return true;
      return [
        p.title,
        p.description,
        Array.isArray(p.technologies) ? p.technologies.join(' ') : '',
        p.pending_features,
        p.next_development_task,
      ].some((v) => String(v ?? '').toLowerCase().includes(q));
    });
  }, [bundle, search, statusFilter]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (p: LocalEntityBase) => {
    setEditing(p);
    setForm({
      title: String(p.title ?? ''),
      description: String(p.description ?? ''),
      technologies: Array.isArray(p.technologies) ? p.technologies.join(', ') : '',
      github_url: String(p.github_url ?? ''),
      live_url: String(p.live_url ?? ''),
      status: String(p.status ?? 'planning'),
      pending_features: String(p.pending_features ?? ''),
      next_development_task: String(p.next_development_task ?? ''),
      notes: String(p.notes ?? ''),
    });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!form.title.trim()) {
      setFormError('Project title is required.');
      return;
    }
    const gh = form.github_url.trim() ? sanitizeExternalUrl(form.github_url) : null;
    if (form.github_url.trim() && !gh) {
      setFormError('GitHub URL must start with http:// or https://.');
      return;
    }
    const live = form.live_url.trim() ? sanitizeExternalUrl(form.live_url) : null;
    if (form.live_url.trim() && !live) {
      setFormError('Live URL must start with http:// or https://.');
      return;
    }
    const techs = form.technologies
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    const payload = {
      title: form.title.trim(),
      description: form.description.trim() || null,
      technologies: techs,
      github_url: gh,
      live_url: live,
      status: form.status,
      pending_features: form.pending_features.trim() || null,
      next_development_task: form.next_development_task.trim() || null,
      notes: form.notes.trim() || null,
    };

    if (editing) {
      await updateLocalRecord('projects', editing, payload);
      notify('Project updated.');
    } else {
      await createLocalRecord('projects', payload);
      notify('Project created.');
    }
    setModalOpen(false);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Projects Tracker</h1>
          <p className="text-xs text-[#94A3B8]">
            Track repositories, stacks, pending features, and linked resources or AI threads.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> New Project
        </button>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-3">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
          <input
            type="text"
            placeholder="Search projects or technologies…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClass} pl-9`}
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={selectClass}
        >
          <option value="all">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="No projects tracked"
          description="Keep your personal builds, hackathon projects, and portfolio repos organized with clear next steps."
          actionLabel="Add first project"
          onAction={openCreate}
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {filtered.map((p) => {
            const techs = Array.isArray(p.technologies) ? (p.technologies as string[]) : [];
            const gh = sanitizeExternalUrl(p.github_url as string | null);
            const live = sanitizeExternalUrl(p.live_url as string | null);
            const rc = bundle?.projRes.filter((l) => l.project_id === p.id).length ?? 0;
            const cc = bundle?.projConv.filter((l) => l.project_id === p.id).length ?? 0;
            const tc = bundle?.taskLinks.filter((l) => l.project_id === p.id).length ?? 0;
            return (
              <div key={p.id} className={`${cardClass} flex flex-col justify-between gap-3`}>
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-[#F1F5F9]">{String(p.title ?? '')}</h3>
                    <StatusBadge value={String(p.status ?? 'planning')} />
                  </div>
                  {Boolean(p.description) && (
                    <p className="text-xs text-[#94A3B8]">{String(p.description)}</p>
                  )}
                  {techs.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {techs.map((t) => (
                        <span
                          key={t}
                          className="rounded-md border border-[#303949] bg-[#151922] px-2 py-0.5 text-[11px] text-[#CBD5E1]"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  )}
                  {Boolean(p.next_development_task) && (
                    <p className="rounded-lg bg-[#151922] px-2.5 py-1.5 text-xs text-[#CBD5E1]">
                      Next: {String(p.next_development_task)}
                    </p>
                  )}
                  <p className="text-[11px] text-[#94A3B8]">
                    {rc} resource(s) · {cc} AI chat(s) · {tc} task(s)
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 border-t border-[#303949] pt-2.5">
                  {gh && (
                    <a href={gh} target="_blank" rel="noopener noreferrer" className={btnSecondary}>
                      GitHub <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {live && (
                    <a href={live} target="_blank" rel="noopener noreferrer" className={btnSecondary}>
                      Live <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  <button type="button" onClick={() => openEdit(p)} className={btnSecondary}>
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button type="button" onClick={() => setDeleting(p)} className={btnDanger}>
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
        title={editing ? 'Edit Project' : 'Add Project'}
      >
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          {formError && (
            <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]">
              {formError}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Project Title *</label>
              <input
                type="text"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className={inputClass}
                required
              />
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
          </div>
          <div>
            <label className={labelClass}>Technologies (comma-separated)</label>
            <input
              type="text"
              value={form.technologies}
              onChange={(e) => setForm({ ...form, technologies: e.target.value })}
              placeholder="React, FastAPI, PostgreSQL"
              className={inputClass}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>GitHub URL</label>
              <input
                type="url"
                value={form.github_url}
                onChange={(e) => setForm({ ...form, github_url: e.target.value })}
                className={inputClass}
              />
            </div>
            <div>
              <label className={labelClass}>Live URL</label>
              <input
                type="url"
                value={form.live_url}
                onChange={(e) => setForm({ ...form, live_url: e.target.value })}
                className={inputClass}
              />
            </div>
          </div>
          <div>
            <label className={labelClass}>Next Development Task</label>
            <input
              type="text"
              value={form.next_development_task}
              onChange={(e) => setForm({ ...form, next_development_task: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Pending Features</label>
            <textarea
              rows={2}
              value={form.pending_features}
              onChange={(e) => setForm({ ...form, pending_features: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Description / Notes</label>
            <textarea
              rows={2}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" className={btnPrimary}>
              {editing ? 'Save Project' : 'Create Project'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move project to Recycle Bin?"
        description={`"${String(deleting?.title ?? '')}" will move to the Recycle Bin. Linked resources and AI chats remain safe.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('projects', deleting);
            notify('Project moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
