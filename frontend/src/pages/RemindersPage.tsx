import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { Bell, CheckCircle2, Clock, Edit2, Plus, Trash2 } from 'lucide-react';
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
import {
  formatDateTimeIST,
  fromDateTimeLocalInput,
  humanizeLabel,
  toDateTimeLocalInput,
} from '../utils/format.ts';

const REPEAT_RULES = ['once', 'retry_30m', 'daily_until_done', 'weekly', 'custom'];

const EMPTY_FORM = {
  title: '',
  message: '',
  remind_at: '',
  repeat_rule: 'once',
  repeat_interval_minutes: 60,
  task_id: '',
  resource_id: '',
};

export function RemindersPage() {
  const { notify } = useToast();
  const [tab, setTab] = useState<'upcoming' | 'missed' | 'completed' | 'logs'>('upcoming');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<LocalEntityBase | null>(null);
  const [deleting, setDeleting] = useState<LocalEntityBase | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [permStatus, setPermStatus] = useState<NotificationPermission | 'unsupported'>(() =>
    typeof Notification === 'undefined' ? 'unsupported' : Notification.permission,
  );

  const bundle = useLiveQuery(async () => {
    const [reminders, logs, tasks, resources] = await Promise.all([
      db.reminders.toArray(),
      db.notification_logs.toArray(),
      db.tasks.toArray(),
      db.learning_resources.toArray(),
    ]);
    return {
      reminders: reminders.filter((r) => !r.deleted_at),
      logs: logs.sort((a, b) => String(b.sent_at ?? '').localeCompare(String(a.sent_at ?? ''))),
      tasks: tasks.filter((t) => !t.deleted_at),
      resources: resources.filter((r) => !r.deleted_at),
    };
  }, []);

  const visibleReminders = useMemo(() => {
    const rows = bundle?.reminders ?? [];
    return rows
      .filter((r) => {
        const s = String(r.status ?? 'scheduled');
        if (tab === 'upcoming') return s === 'scheduled' || s === 'snoozed';
        if (tab === 'missed') return s === 'missed';
        if (tab === 'completed') return s === 'completed' || s === 'cancelled';
        return false;
      })
      .sort((a, b) => String(a.remind_at ?? '').localeCompare(String(b.remind_at ?? '')));
  }, [bundle, tab]);

  const requestNotificationPermission = async () => {
    if (typeof Notification === 'undefined') return;
    const result = await Notification.requestPermission();
    setPermStatus(result);
    notify(
      result === 'granted'
        ? 'Browser notifications enabled.'
        : 'Browser notifications blocked. In-app reminders still work.',
      result === 'granted' ? 'success' : 'info',
    );
  };

  const openCreate = () => {
    setEditing(null);
    const soon = new Date(Date.now() + 60 * 60 * 1000);
    setForm({ ...EMPTY_FORM, remind_at: toDateTimeLocalInput(soon.toISOString()) });
    setModalOpen(true);
  };

  const openEdit = (r: LocalEntityBase) => {
    setEditing(r);
    setForm({
      title: String(r.title ?? ''),
      message: String(r.message ?? ''),
      remind_at: toDateTimeLocalInput(r.remind_at as string | null),
      repeat_rule: String(r.repeat_rule ?? 'once'),
      repeat_interval_minutes: Number(r.repeat_interval_minutes ?? 60),
      task_id: String(r.task_id ?? ''),
      resource_id: String(r.resource_id ?? ''),
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const iso = fromDateTimeLocalInput(form.remind_at);
    if (!form.title.trim() || !iso) return;
    const payload = {
      title: form.title.trim(),
      message: form.message.trim() || null,
      remind_at: iso,
      repeat_rule: form.repeat_rule,
      repeat_interval_minutes:
        form.repeat_rule === 'custom' ? Math.max(5, Number(form.repeat_interval_minutes) || 60) : null,
      task_id: form.task_id || null,
      resource_id: form.resource_id || null,
      status: editing ? editing.status : 'scheduled',
    };
    if (editing) {
      await updateLocalRecord('reminders', editing, payload);
      notify('Reminder updated.');
    } else {
      await createLocalRecord('reminders', payload);
      notify('Reminder scheduled.');
    }
    setModalOpen(false);
  };

  const snooze30 = async (r: LocalEntityBase) => {
    const until = new Date(Date.now() + 30 * 60 * 1000).toISOString();
    await updateLocalRecord('reminders', r, {
      status: 'snoozed',
      snoozed_until: until,
      remind_at: until,
    });
    notify('Snoozed for 30 minutes.');
  };

  const completeReminder = async (r: LocalEntityBase) => {
    await updateLocalRecord('reminders', r, {
      status: 'completed',
      completed_at: new Date().toISOString(),
    });
    notify('Reminder completed.');
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Reminders & Notifications</h1>
          <p className="text-xs text-[#94A3B8]">
            In-app & browser reminders with recurrence rules, snooze, and notification history.
          </p>
        </div>
        <button type="button" onClick={openCreate} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> New Reminder
        </button>
      </div>

      {/* Browser notification capability notice */}
      {permStatus !== 'granted' && (
        <div className="flex flex-col justify-between gap-2 rounded-xl border border-[#303949] bg-[#202633] px-4 py-3 text-xs sm:flex-row sm:items-center">
          <span className="text-[#94A3B8]">
            {permStatus === 'unsupported'
              ? 'This browser does not support desktop notifications. In-app reminders remain active.'
              : 'Enable browser notifications for desktop alerts when the tab is open. Background Web Push can be added later.'}
          </span>
          {permStatus === 'default' && (
            <button
              type="button"
              onClick={() => void requestNotificationPermission()}
              className={btnSecondary}
            >
              Enable Notifications
            </button>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5">
        {(['upcoming', 'missed', 'completed', 'logs'] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
              tab === t
                ? 'border-[#F59E0B] bg-[#F59E0B]/15 text-[#F59E0B]'
                : 'border-[#303949] bg-[#202633] text-[#94A3B8] hover:text-[#F1F5F9]'
            }`}
          >
            {t === 'logs' ? 'Notification History' : t}
          </button>
        ))}
      </div>

      {tab === 'logs' ? (
        (bundle?.logs.length ?? 0) === 0 ? (
          <EmptyState
            icon={Bell}
            title="No notification history yet"
            description="Completed, snoozed, and delivered reminders will be recorded in this read-only log."
          />
        ) : (
          <div className={`${cardClass} divide-y divide-[#303949]`}>
            {(bundle?.logs ?? []).map((l) => (
              <div key={l.id} className="flex items-center justify-between gap-2 py-2.5 text-xs">
                <div className="flex items-center gap-2">
                  <StatusBadge value={String(l.delivery_status ?? 'sent')} />
                  <span className="text-[#CBD5E1]">{humanizeLabel(String(l.channel ?? 'in_app'))}</span>
                </div>
                <span className="text-[#94A3B8]">{formatDateTimeIST(String(l.sent_at ?? ''))}</span>
              </div>
            ))}
          </div>
        )
      ) : visibleReminders.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={`No ${tab} reminders`}
          description="Schedule study nudges, task deadlines, or your Sunday Weekly Review reminder."
          actionLabel="Schedule reminder"
          onAction={openCreate}
        />
      ) : (
        <div className="space-y-2">
          {visibleReminders.map((r) => (
            <div
              key={r.id}
              className={`${cardClass} flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between`}
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-[#F1F5F9]">{String(r.title ?? '')}</span>
                  <StatusBadge value={String(r.status ?? 'scheduled')} />
                  <span className="rounded bg-[#151922] px-1.5 py-0.5 text-[11px] text-[#94A3B8]">
                    {humanizeLabel(String(r.repeat_rule ?? 'once'))}
                  </span>
                </div>
                <p className="text-xs text-[#94A3B8]">
                  {formatDateTimeIST(String(r.remind_at ?? ''))}
                  {r.message ? ` · ${String(r.message)}` : ''}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {r.status !== 'completed' && (
                  <>
                    <button type="button" onClick={() => void snooze30(r)} className={btnSecondary}>
                      <Clock className="h-3 w-3" /> +30m
                    </button>
                    <button type="button" onClick={() => void completeReminder(r)} className={btnSecondary}>
                      <CheckCircle2 className="h-3 w-3 text-[#10B981]" /> Done
                    </button>
                  </>
                )}
                <button type="button" onClick={() => openEdit(r)} className={btnSecondary}>
                  <Edit2 className="h-3 w-3" />
                </button>
                <button type="button" onClick={() => setDeleting(r)} className={btnDanger}>
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Reminder' : 'Schedule Reminder'}
      >
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          <div>
            <label className={labelClass}>Title *</label>
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. Sunday Weekly Review & Backup"
              className={inputClass}
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Remind At *</label>
              <input
                type="datetime-local"
                value={form.remind_at}
                onChange={(e) => setForm({ ...form, remind_at: e.target.value })}
                className={inputClass}
                required
              />
            </div>
            <div>
              <label className={labelClass}>Repeat Rule</label>
              <select
                value={form.repeat_rule}
                onChange={(e) => setForm({ ...form, repeat_rule: e.target.value })}
                className={selectClass}
              >
                {REPEAT_RULES.map((rule) => (
                  <option key={rule} value={rule}>
                    {humanizeLabel(rule)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {form.repeat_rule === 'custom' && (
            <div>
              <label className={labelClass}>Repeat Interval (minutes)</label>
              <input
                type="number"
                min={5}
                value={form.repeat_interval_minutes}
                onChange={(e) =>
                  setForm({ ...form, repeat_interval_minutes: Number(e.target.value) || 60 })
                }
                className={inputClass}
              />
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Link Task</label>
              <select
                value={form.task_id}
                onChange={(e) => setForm({ ...form, task_id: e.target.value })}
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
            <div>
              <label className={labelClass}>Link Resource</label>
              <select
                value={form.resource_id}
                onChange={(e) => setForm({ ...form, resource_id: e.target.value })}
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
          </div>
          <div>
            <label className={labelClass}>Message</label>
            <textarea
              rows={2}
              value={form.message}
              onChange={(e) => setForm({ ...form, message: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" className={btnPrimary}>
              {editing ? 'Save Reminder' : 'Schedule'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deleting != null}
        onClose={() => setDeleting(null)}
        title="Move reminder to Recycle Bin?"
        description={`"${String(deleting?.title ?? '')}" will move to the Recycle Bin.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deleting) {
            await softDeleteLocalRecord('reminders', deleting);
            notify('Reminder moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
