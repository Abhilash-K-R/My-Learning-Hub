import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import {
  Edit2,
  ExternalLink,
  KeyRound,
  Plus,
  Search,
  ShieldAlert,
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
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import {
  createLocalRecord,
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';
import { sanitizeExternalUrl } from '../utils/format.ts';

const CATEGORIES = ['ai', 'code', 'hosting', 'college', 'course', 'internship', 'other'];
const PURPOSES = ['personal', 'college', 'projects', 'work', 'learning', 'other'];

const EMPTY_FORM = {
  service_name: '',
  registered_email: '',
  category: 'ai',
  purpose_label: 'personal',
  login_url: '',
  notes: '',
};

export function AccountsPage() {
  const { notify } = useToast();
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const bundle = useLiveQuery(async () => {
    const [accounts, conversations, resLinks] = await Promise.all([
      db.accounts.toArray(),
      db.ai_conversations.toArray(),
      db.resource_accounts.toArray(),
    ]);
    const activeConv = conversations.filter((c) => !c.deleted_at);
    const activeLinks = resLinks.filter((l) => !l.deleted_at);
    return {
      accounts: accounts.filter((a) => !a.deleted_at),
      convCountByAcc: activeConv.reduce<Record<string, number>>((acc, c) => {
        if (c.account_id) {
          const id = String(c.account_id);
          acc[id] = (acc[id] ?? 0) + 1;
        }
        return acc;
      }, {}),
      resCountByAcc: activeLinks.reduce<Record<string, number>>((acc, l) => {
        const id = String(l.account_id);
        acc[id] = (acc[id] ?? 0) + 1;
        return acc;
      }, {}),
    };
  }, []);

  const filtered = useMemo(() => {
    const rows = bundle?.accounts ?? [];
    const q = search.trim().toLowerCase();
    return rows
      .filter((a) => {
        if (categoryFilter !== 'all' && a.category !== categoryFilter) return false;
        if (!q) return true;
        return [a.service_name, a.registered_email, a.category, a.purpose_label, a.notes].some(
          (v) => String(v ?? '').toLowerCase().includes(q),
        );
      })
      .sort((a, b) => String(a.service_name ?? '').localeCompare(String(b.service_name ?? '')));
  }, [bundle, search, categoryFilter]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (a: LocalEntityBase) => {
    setEditing(a);
    setForm({
      service_name: String(a.service_name ?? ''),
      registered_email: String(a.registered_email ?? ''),
      category: String(a.category ?? 'other'),
      purpose_label: String(a.purpose_label ?? 'personal'),
      login_url: String(a.login_url ?? ''),
      notes: String(a.notes ?? ''),
    });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const serviceName = form.service_name.trim();
    const email = form.registered_email.trim().toLowerCase();
    if (!serviceName || !email || !email.includes('@')) {
      setFormError('Service name and a valid registered email are required.');
      return;
    }

    // Mirror the DB partial unique index: lower(trim(service_name)), lower(trim(registered_email))
    const dup = (bundle?.accounts ?? []).find(
      (a) =>
        a.id !== editing?.id &&
        String(a.service_name ?? '').trim().toLowerCase() === serviceName.toLowerCase() &&
        String(a.registered_email ?? '').trim().toLowerCase() === email,
    );
    if (dup) {
      setFormError(
        `An active account for "${serviceName}" with "${email}" already exists.`,
      );
      return;
    }

    const cleanUrl = form.login_url.trim() ? sanitizeExternalUrl(form.login_url) : null;
    if (form.login_url.trim() && !cleanUrl) {
      setFormError('Login URL must start with http:// or https://.');
      return;
    }

    const payload: Record<string, unknown> = {
      service_name: serviceName,
      registered_email: email,
      category: form.category,
      purpose_label: form.purpose_label,
      login_url: cleanUrl,
      notes: form.notes.trim() || null,
    };

    if (editing) {
      await updateLocalRecord('accounts', editing, payload);
      notify('Account updated.');
    } else {
      await createLocalRecord('accounts', payload);
      notify('Account added to directory.');
    }
    setModalOpen(false);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Accounts Manager</h1>
          <p className="text-xs text-[#94A3B8]">
            A directory of which email/account belongs to each service.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> Add Account
        </button>
      </div>

      {/* Mandatory Security Banner */}
      <div className="flex items-start gap-2.5 rounded-xl border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-4 py-3 text-xs text-[#FCD34D]">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#F59E0B]" />
        <span>
          <strong>Directory only — never store secrets here.</strong> Do not enter passwords, OTPs,
          recovery codes, API keys, or session tokens in Notes or any other field. Use a dedicated
          password manager for credentials.
        </span>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-3">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
          <input
            type="text"
            placeholder="Search service, email, purpose…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClass} pl-9`}
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className={selectClass}
        >
          <option value="all">All Categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c.charAt(0).toUpperCase() + c.slice(1)}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={KeyRound}
          title="No accounts listed"
          description="Track which email you used for ChatGPT, GitHub, Render, Neon, college portals, and courses."
          actionLabel="Add first account"
          onAction={openCreate}
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((a) => {
            const safeUrl = sanitizeExternalUrl(a.login_url as string | null);
            const chatsCount = bundle?.convCountByAcc[a.id] ?? 0;
            const resCount = bundle?.resCountByAcc[a.id] ?? 0;
            return (
              <div key={a.id} className={`${cardClass} flex flex-col justify-between gap-3`}>
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-[#F1F5F9]">
                        {String(a.service_name ?? '')}
                      </h3>
                      <p className="mt-0.5 truncate font-mono text-xs text-[#F59E0B]">
                        {String(a.registered_email ?? '')}
                      </p>
                    </div>
                    <StatusBadge value={String(a.category ?? 'other')} />
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]">
                    <StatusBadge value={String(a.purpose_label ?? 'personal')} />
                    <span>{chatsCount} AI chat(s)</span>
                    <span>· {resCount} resource(s)</span>
                  </div>
                  {Boolean(a.notes) && (
                    <p className="text-xs text-[#94A3B8]">{String(a.notes)}</p>
                  )}
                </div>
                <div className="flex items-center gap-1.5 border-t border-[#303949] pt-2.5">
                  {safeUrl && (
                    <a
                      href={safeUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={btnSecondary}
                    >
                      Login <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  <button type="button" onClick={() => openEdit(a)} className={btnSecondary}>
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button type="button" onClick={() => setDeleting(a)} className={btnDanger}>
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
        title={editing ? 'Edit Account Entry' : 'Add Account Entry'}
        subtitle="Never store passwords, OTPs, or recovery codes."
      >
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          {formError && (
            <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]">
              {formError}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Service Name *</label>
              <input
                type="text"
                value={form.service_name}
                onChange={(e) => setForm({ ...form, service_name: e.target.value })}
                placeholder="e.g. ChatGPT, GitHub, Neon"
                className={inputClass}
                required
              />
            </div>
            <div>
              <label className={labelClass}>Registered Email *</label>
              <input
                type="email"
                value={form.registered_email}
                onChange={(e) => setForm({ ...form, registered_email: e.target.value })}
                placeholder="you@example.com"
                className={inputClass}
                required
              />
            </div>
            <div>
              <label className={labelClass}>Category</label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className={selectClass}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.charAt(0).toUpperCase() + c.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Purpose</label>
              <select
                value={form.purpose_label}
                onChange={(e) => setForm({ ...form, purpose_label: e.target.value })}
                className={selectClass}
              >
                {PURPOSES.map((p) => (
                  <option key={p} value={p}>
                    {p.charAt(0).toUpperCase() + p.slice(1)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className={labelClass}>Login URL</label>
            <input
              type="url"
              value={form.login_url}
              onChange={(e) => setForm({ ...form, login_url: e.target.value })}
              placeholder="https://..."
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Notes (NO passwords / OTPs / recovery codes)</label>
            <textarea
              rows={2}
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
              {editing ? 'Save Changes' : 'Add Account'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move account entry to Recycle Bin?"
        description={`"${String(deleting?.service_name ?? '')} (${String(deleting?.registered_email ?? '')})" will move to the Recycle Bin. Linked AI conversations and resources will stay intact.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('accounts', deleting);
            notify('Account moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
