import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { Bot, Edit2, ExternalLink, Plus, Search, Trash2 } from 'lucide-react';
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
  removeJoinLink,
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';
import { formatDateTimeIST, sanitizeExternalUrl } from '../utils/format.ts';

const PLATFORMS = ['chatgpt', 'gemini', 'claude', 'other'];
const STATUSES = ['active', 'paused', 'completed', 'archived'];

const EMPTY_FORM = {
  title: '',
  platform: 'chatgpt',
  platform_other_name: '',
  url: '',
  account_id: '',
  category: '',
  status: 'active',
  last_discussed_topic: '',
  next_action: '',
  notes: '',
  track_id: '',
  project_id: '',
};

export function ConversationsPage() {
  const { notify } = useToast();
  const [search, setSearch] = useState('');
  const [platformFilter, setPlatformFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const bundle = useLiveQuery(async () => {
    const [conversations, accounts, tracks, projects, trackConv, projConv] = await Promise.all([
      db.ai_conversations.toArray(),
      db.accounts.toArray(),
      db.learning_tracks.toArray(),
      db.projects.toArray(),
      db.track_conversations.toArray(),
      db.project_conversations.toArray(),
    ]);
    return {
      conversations: conversations.filter((c) => !c.deleted_at),
      accounts: accounts.filter((a) => !a.deleted_at),
      tracks: tracks.filter((t) => !t.deleted_at),
      projects: projects.filter((p) => !p.deleted_at),
      trackConv: trackConv.filter((l) => !l.deleted_at),
      projConv: projConv.filter((l) => !l.deleted_at),
    };
  }, []);

  const accountMap = useMemo(
    () => new Map((bundle?.accounts ?? []).map((a) => [a.id, a])),
    [bundle],
  );

  const filtered = useMemo(() => {
    const rows = bundle?.conversations ?? [];
    const q = search.trim().toLowerCase();
    return rows
      .filter((c) => {
        if (platformFilter !== 'all' && c.platform !== platformFilter) return false;
        if (!q) return true;
        const acc = c.account_id ? accountMap.get(String(c.account_id)) : null;
        return [
          c.title,
          c.platform,
          c.platform_other_name,
          c.category,
          c.last_discussed_topic,
          c.notes,
          c.next_action,
          acc?.registered_email,
          acc?.service_name,
        ].some((v) => String(v ?? '').toLowerCase().includes(q));
      })
      .sort((a, b) =>
        String(b.last_activity_at ?? b.updated_at ?? '').localeCompare(
          String(a.last_activity_at ?? a.updated_at ?? ''),
        ),
      );
  }, [bundle, search, platformFilter, accountMap]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (c: LocalEntityBase) => {
    const tr = bundle?.trackConv.find((l) => l.conversation_id === c.id);
    const pr = bundle?.projConv.find((l) => l.conversation_id === c.id);
    setEditing(c);
    setForm({
      title: String(c.title ?? ''),
      platform: String(c.platform ?? 'chatgpt'),
      platform_other_name: String(c.platform_other_name ?? ''),
      url: String(c.url ?? ''),
      account_id: String(c.account_id ?? ''),
      category: String(c.category ?? ''),
      status: String(c.status ?? 'active'),
      last_discussed_topic: String(c.last_discussed_topic ?? ''),
      next_action: String(c.next_action ?? ''),
      notes: String(c.notes ?? ''),
      track_id: String(tr?.track_id ?? ''),
      project_id: String(pr?.project_id ?? ''),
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

    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      platform: form.platform,
      platform_other_name: form.platform === 'other' ? form.platform_other_name.trim() || null : null,
      url: cleanUrl,
      account_id: form.account_id || null,
      category: form.category.trim() || null,
      status: form.status,
      last_discussed_topic: form.last_discussed_topic.trim() || null,
      next_action: form.next_action.trim() || null,
      notes: form.notes.trim() || null,
      last_activity_at: new Date().toISOString(),
    };

    try {
      let convId: string;
      if (editing) {
        await updateLocalRecord('ai_conversations', editing, payload);
        convId = editing.id;
        notify('AI conversation updated.');
      } else {
        convId = await createLocalRecord('ai_conversations', payload);
        notify('AI conversation saved.');
      }
      const prevTrack = bundle?.trackConv.find((l) => l.conversation_id === convId);
      if (prevTrack && prevTrack.track_id !== form.track_id) {
        await removeJoinLink('track_conversations', prevTrack);
      }
      if (form.track_id) {
        await ensureJoinLink('track_conversations', {
          track_id: form.track_id,
          conversation_id: convId,
        });
      }
      const prevProj = bundle?.projConv.find((l) => l.conversation_id === convId);
      if (prevProj && prevProj.project_id !== form.project_id) {
        await removeJoinLink('project_conversations', prevProj);
      }
      if (form.project_id) {
        await ensureJoinLink('project_conversations', {
          project_id: form.project_id,
          conversation_id: convId,
        });
      }
      setModalOpen(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save conversation.');
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">AI Conversations</h1>
          <p className="text-xs text-[#94A3B8]">
            Never lose a ChatGPT, Gemini, or Claude thread—or forget which account you used.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> Add AI Chat
        </button>
      </div>

      {/* Platform pills & search */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap gap-1.5">
          {['all', ...PLATFORMS].map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPlatformFilter(p)}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                platformFilter === p
                  ? 'border-[#F59E0B] bg-[#F59E0B]/15 text-[#F59E0B]'
                  : 'border-[#303949] bg-[#202633] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              {p === 'all' ? 'All' : p.charAt(0).toUpperCase() + p.slice(1)}
            </button>
          ))}
        </div>
        <div className="relative flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
          <input
            type="text"
            placeholder="Search title, topic, account email…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClass} pl-9`}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={Bot}
          title="No AI conversations saved"
          description="Keep your important ChatGPT, Gemini, and Claude links organized with the exact account email and next action."
          actionLabel="Add first conversation"
          onAction={openCreate}
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {filtered.map((c) => {
            const safeUrl = sanitizeExternalUrl(c.url as string | null);
            const acc = c.account_id ? accountMap.get(String(c.account_id)) : null;
            return (
              <div key={c.id} className={`${cardClass} flex flex-col justify-between gap-3`}>
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-[#F1F5F9]">
                        {String(c.title ?? '')}
                      </h3>
                      <p className="mt-0.5 text-[11px] text-[#94A3B8]">
                        {acc
                          ? `Account: ${String(acc.service_name)} (${String(acc.registered_email)})`
                          : 'No account linked'}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <StatusBadge
                        value={String(c.platform ?? 'other')}
                        label={
                          c.platform === 'other' && c.platform_other_name
                            ? String(c.platform_other_name)
                            : undefined
                        }
                      />
                      <StatusBadge value={String(c.status ?? 'active')} />
                    </div>
                  </div>
                  {Boolean(c.last_discussed_topic) && (
                    <p className="text-xs text-[#CBD5E1]">
                      <span className="text-[#94A3B8]">Last topic:</span>{' '}
                      {String(c.last_discussed_topic)}
                    </p>
                  )}
                  {Boolean(c.next_action) && (
                    <p className="rounded-lg bg-[#151922] px-2.5 py-1.5 text-xs text-[#CBD5E1]">
                      Next: {String(c.next_action)}
                    </p>
                  )}
                  <p className="text-[11px] text-[#94A3B8]">
                    Updated {formatDateTimeIST(c.last_activity_at as string | null)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 border-t border-[#303949] pt-2.5">
                  {safeUrl && (
                    <a
                      href={safeUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={btnSecondary}
                    >
                      Open Chat <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  <button type="button" onClick={() => openEdit(c)} className={btnSecondary}>
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button type="button" onClick={() => setDeleting(c)} className={btnDanger}>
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
        title={editing ? 'Edit AI Conversation' : 'Add AI Conversation'}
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
              placeholder="e.g. FastAPI JWT Auth Debugging"
              className={inputClass}
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Platform</label>
              <select
                value={form.platform}
                onChange={(e) => setForm({ ...form, platform: e.target.value })}
                className={selectClass}
              >
                {PLATFORMS.map((p) => (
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
                    {s.charAt(0).toUpperCase() + s.slice(1)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {form.platform === 'other' && (
            <div>
              <label className={labelClass}>Platform Name</label>
              <input
                type="text"
                value={form.platform_other_name}
                onChange={(e) => setForm({ ...form, platform_other_name: e.target.value })}
                placeholder="e.g. Perplexity, DeepSeek"
                className={inputClass}
              />
            </div>
          )}
          <div>
            <label className={labelClass}>Conversation URL</label>
            <input
              type="url"
              value={form.url}
              onChange={(e) => setForm({ ...form, url: e.target.value })}
              placeholder="https://chatgpt.com/c/..."
              className={inputClass}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Account Used</label>
              <select
                value={form.account_id}
                onChange={(e) => setForm({ ...form, account_id: e.target.value })}
                className={selectClass}
              >
                <option value="">None / Unassigned</option>
                {(bundle?.accounts ?? []).map((a) => (
                  <option key={a.id} value={a.id}>
                    {String(a.service_name)} — {String(a.registered_email)}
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
                placeholder="e.g. Debugging, Learning, Project"
                className={inputClass}
              />
            </div>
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
          </div>
          <div>
            <label className={labelClass}>Last Discussed Topic</label>
            <input
              type="text"
              value={form.last_discussed_topic}
              onChange={(e) => setForm({ ...form, last_discussed_topic: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Next Action</label>
            <input
              type="text"
              value={form.next_action}
              onChange={(e) => setForm({ ...form, next_action: e.target.value })}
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
              {editing ? 'Save Changes' : 'Save Conversation'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move AI conversation to Recycle Bin?"
        description={`"${String(deleting?.title ?? '')}" will move to the Recycle Bin. Its linked account, track, and project remain untouched.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('ai_conversations', deleting);
            notify('Moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
