import { useState } from 'react';
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ui/ConfirmDialog.tsx';
import {
  btnDanger,
  btnPrimary,
  btnSecondary,
  cardClass,
  selectClass,
} from '../components/ui/FormFields.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { apiFetch } from '../services/auth.ts';
import { runSyncCycle } from '../sync/syncEngine.ts';

const CSV_TABLES = [
  'learning_resources',
  'ai_conversations',
  'accounts',
  'projects',
  'tasks',
  'roadmap_topics',
  'activity_logs',
  'reminders',
  'focus_sessions',
];

export function BackupSettingsPage() {
  const { notify } = useToast();
  const [csvTable, setCsvTable] = useState('learning_resources');
  const [parsedBackup, setParsedBackup] = useState<Record<string, unknown> | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [validation, setValidation] = useState<{
    valid: boolean;
    counts: Record<string, number>;
    warnings: string[];
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [replaceOpen, setReplaceOpen] = useState(false);

  const downloadJsonBackup = async () => {
    setBusy(true);
    try {
      const data = await apiFetch<Record<string, unknown>>('/backup/export.json');
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `my-learning-hub-backup-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      notify('JSON backup downloaded.');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Export failed.', 'error');
    } finally {
      setBusy(false);
    }
  };

  const downloadCsv = async () => {
    setBusy(true);
    try {
      const resp = await fetch(`/api/backup/export.csv?table=${encodeURIComponent(csvTable)}`, {
        credentials: 'same-origin',
      });
      if (!resp.ok) throw new Error('CSV export failed.');
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${csvTable}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      notify(`Exported ${csvTable}.csv.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'CSV export failed.', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFileName(file.name);
    setValidation(null);
    setParsedBackup(null);
    try {
      const text = await file.text();
      const json = JSON.parse(text) as Record<string, unknown>;
      setParsedBackup(json);
      const res = await apiFetch<{
        valid: boolean;
        counts: Record<string, number>;
        warnings: string[];
      }>('/backup/validate', {
        method: 'POST',
        body: JSON.stringify(json),
      });
      setValidation(res);
      notify('Backup validated cleanly — ready to restore.');
    } catch (err) {
      notify(
        err instanceof Error ? err.message : 'Invalid JSON backup file. No data was modified.',
        'error',
      );
    } finally {
      e.target.value = '';
    }
  };

  const runRestore = async (mode: 'merge' | 'replace') => {
    if (!parsedBackup) return;
    setBusy(true);
    try {
      await apiFetch('/backup/restore', {
        method: 'POST',
        body: JSON.stringify({
          mode,
          confirm_replace: mode === 'replace',
          backup: parsedBackup,
        }),
      });
      notify(`Backup restored in ${mode} mode.`);
      void runSyncCycle();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Restore failed safely.', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Backup & Settings</h1>
        <p className="text-xs text-[#94A3B8]">
          Own your data completely. Export full JSON backups or CSV tables anytime at ₹0 cost.
        </p>
      </div>

      {/* Export JSON */}
      <div className={`${cardClass} space-y-3`}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold">Full JSON Backup</h2>
            <p className="mt-1 text-xs text-[#94A3B8]">
              Includes all 10 domain modules, 7 join relationship tables, activity/notification logs, and Recycle Bin metadata. Excludes session tokens, Google identity keys, and push subscriptions.
            </p>
          </div>
          <button type="button" disabled={busy} onClick={() => void downloadJsonBackup()} className={btnPrimary}>
            <Download className="h-3.5 w-3.5" /> Export JSON
          </button>
        </div>
      </div>

      {/* Export CSV */}
      <div className={`${cardClass} space-y-3`}>
        <h2 className="text-sm font-semibold">Export CSV Table</h2>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <select
            value={csvTable}
            onChange={(e) => setCsvTable(e.target.value)}
            className={`${selectClass} sm:max-w-xs`}
          >
            {CSV_TABLES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <button type="button" disabled={busy} onClick={() => void downloadCsv()} className={btnSecondary}>
            <FileSpreadsheet className="h-3.5 w-3.5" /> Download CSV
          </button>
        </div>
      </div>

      {/* Validate & Restore */}
      <div className={`${cardClass} space-y-4`}>
        <div>
          <h2 className="text-sm font-semibold">Validate & Restore Backup</h2>
          <p className="mt-1 text-xs text-[#94A3B8]">
            Every uploaded JSON backup runs dry-run validation before any database record is modified.
          </p>
        </div>

        <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[#303949] bg-[#151922] px-4 py-6 text-xs text-[#94A3B8] transition-colors hover:border-[#F59E0B] hover:text-[#F1F5F9]">
          <Upload className="h-4 w-4 text-[#F59E0B]" />
          <span>{fileName ? `Selected: ${fileName}` : 'Choose a My Learning Hub .json backup file'}</span>
          <input
            type="file"
            accept=".json,application/json"
            onChange={(e) => void handleFileSelected(e)}
            className="hidden"
          />
        </label>

        {validation?.valid && (
          <div className="space-y-3 rounded-xl border border-[#10B981]/30 bg-[#10B981]/10 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#6EE7B7]">
              <CheckCircle2 className="h-4 w-4" /> Backup validated — ready to restore
            </div>
            <div className="grid grid-cols-2 gap-1.5 text-[11px] text-[#CBD5E1] sm:grid-cols-4">
              {Object.entries(validation.counts)
                .filter(([, n]) => n > 0)
                .map(([table, n]) => (
                  <span key={table} className="rounded bg-[#151922] px-2 py-1">
                    {table}: <strong className="font-mono text-[#F59E0B]">{n}</strong>
                  </span>
                ))}
            </div>
            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => void runRestore('merge')}
                className={btnPrimary}
              >
                Restore (Merge Safely)
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => setReplaceOpen(true)}
                className={btnDanger}
              >
                Replace Workspace
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Security & Privacy */}
      <div className={`${cardClass} flex items-start gap-3`}>
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#10B981]" />
        <div className="space-y-1 text-xs text-[#94A3B8]">
          <p className="font-semibold text-[#F1F5F9]">Security & Offline Storage</p>
          <p>
            Authentication uses secure <code className="font-mono text-[#F59E0B]">HttpOnly</code> cookies and double-submit CSRF tokens — zero session tokens are ever stored in <code className="font-mono">localStorage</code> or IndexedDB.
          </p>
          <p>
            Signing out clears this device&apos;s IndexedDB immediately. If you are offline during sign-out, server-side session revocation cannot be confirmed until you reconnect.
          </p>
        </div>
      </div>

      <ConfirmDialog
        open={replaceOpen}
        onClose={() => setReplaceOpen(false)}
        title="Replace current workspace?"
        description="Replace mode deletes existing mutable records and replaces them with the uploaded backup inside a single PostgreSQL transaction (append-only activity logs remain intact)."
        confirmLabel="Replace Data"
        danger
        requireText="REPLACE"
        onConfirm={async () => runRestore('replace')}
      />
    </div>
  );
}
