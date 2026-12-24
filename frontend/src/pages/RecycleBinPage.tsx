import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, RotateCcw, Trash2 } from 'lucide-react';
import { ConfirmDialog } from '../components/ui/ConfirmDialog.tsx';
import { EmptyState } from '../components/ui/EmptyState.tsx';
import { btnDanger, btnSecondary, cardClass } from '../components/ui/FormFields.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { apiFetch } from '../services/auth.ts';
import { runSyncCycle } from '../sync/syncEngine.ts';
import { formatDateTimeIST, humanizeLabel } from '../utils/format.ts';

interface DeletedItemRow {
  id: string;
  entity_type: string;
  entity_id: string;
  display_title: string;
  deleted_at: string;
  purge_after: string;
  grouped_topics_count?: number;
}

export function RecycleBinPage() {
  const { notify } = useToast();
  const [items, setItems] = useState<DeletedItemRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [purgingItem, setPurgingItem] = useState<DeletedItemRow | null>(null);
  const [emptyConfirmOpen, setEmptyConfirmOpen] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const rows = await apiFetch<DeletedItemRow[]>('/recycle-bin');
      setItems(rows);
    } catch (err) {
      notify(
        err instanceof Error ? err.message : 'Unable to load Recycle Bin while offline.',
        'info',
      );
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRestore = async (item: DeletedItemRow) => {
    try {
      const res = await apiFetch<{ status: string; restored_topics_count?: number }>(
        `/recycle-bin/${item.id}/restore`,
        { method: 'POST' },
      );
      const extra =
        res.restored_topics_count && res.restored_topics_count > 0
          ? ` (plus ${res.restored_topics_count} nested topic(s))`
          : '';
      notify(`Restored "${item.display_title}"${extra}.`);
      await load();
      void runSyncCycle();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Restore failed.', 'error');
    }
  };

  const handlePurge = async () => {
    if (!purgingItem) return;
    try {
      await apiFetch(`/recycle-bin/${purgingItem.id}?confirm=true`, { method: 'DELETE' });
      notify(`Permanently deleted "${purgingItem.display_title}".`);
      await load();
      void runSyncCycle();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Permanent deletion failed.', 'error');
    }
  };

  const handleEmptyBin = async () => {
    try {
      const res = await apiFetch<{ purged_count: number }>('/recycle-bin/empty', {
        method: 'POST',
        body: JSON.stringify({ confirm: true }),
      });
      notify(`Recycle Bin emptied (${res.purged_count} item(s) permanently purged).`);
      await load();
      void runSyncCycle();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not empty Recycle Bin.', 'error');
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Recycle Bin</h1>
          <p className="text-xs text-[#94A3B8]">
            Soft-deleted items stay recoverable until their retention date or permanent deletion.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void load()} className={btnSecondary}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          {items.length > 0 && (
            <button type="button" onClick={() => setEmptyConfirmOpen(true)} className={btnDanger}>
              <Trash2 className="h-3.5 w-3.5" /> Empty Bin
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className={`${cardClass} py-12 text-center text-xs text-[#94A3B8]`}>
          Loading Recycle Bin…
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Trash2}
          title="Recycle Bin is empty"
          description="Deleted resources, tasks, projects, tracks, accounts, and AI conversations will appear here for safe recovery."
        />
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <div
              key={item.id}
              className={`${cardClass} flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between`}
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-sm font-medium text-[#F1F5F9]">
                    {item.display_title}
                  </span>
                  <StatusBadge value="archived" label={humanizeLabel(item.entity_type)} />
                  {item.grouped_topics_count ? (
                    <span className="rounded bg-[#151922] px-1.5 py-0.5 text-[11px] text-[#F59E0B]">
                      +{item.grouped_topics_count} topic(s)
                    </span>
                  ) : null}
                </div>
                <p className="text-[11px] text-[#94A3B8]">
                  Deleted {formatDateTimeIST(item.deleted_at)} · Purge after{' '}
                  {formatDateTimeIST(item.purge_after)}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                <button type="button" onClick={() => void handleRestore(item)} className={btnSecondary}>
                  <RotateCcw className="h-3 w-3 text-[#10B981]" /> Restore
                </button>
                <button type="button" onClick={() => setPurgingItem(item)} className={btnDanger}>
                  <Trash2 className="h-3 w-3" /> Delete Forever
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={purgingItem != null}
        onClose={() => setPurgingItem(null)}
        title="Permanently delete this record?"
        description={`"${purgingItem?.display_title ?? ''}" will be permanently removed from the database and propagated as a tombstone to all devices. This cannot be undone.`}
        confirmLabel="Delete Permanently"
        danger
        onConfirm={handlePurge}
      />

      <ConfirmDialog
        open={emptyConfirmOpen}
        onClose={() => setEmptyConfirmOpen(false)}
        title="Empty entire Recycle Bin?"
        description="Every record in the Recycle Bin will be permanently purged. Linked active records stay safe."
        confirmLabel="Empty Recycle Bin"
        danger
        requireText="EMPTY"
        onConfirm={handleEmptyBin}
      />
    </div>
  );
}
