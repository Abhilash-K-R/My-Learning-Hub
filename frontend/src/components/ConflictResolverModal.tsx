import { useEffect, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { AlertTriangle, Check, X } from 'lucide-react';
import { type LocalSyncConflict, db } from '../database/db.ts';
import { resolveConflictOnServer } from '../sync/syncEngine.ts';

interface ConflictResolverModalProps {
  open: boolean;
  onClose: () => void;
}

const IGNORED_DIFF_KEYS = new Set(['id', 'user_id', 'version', 'sync_seq', 'created_at', 'updated_at', 'sync_status']);

export function ConflictResolverModal({ open, onClose }: ConflictResolverModalProps) {
  const conflicts = useLiveQuery(
    () => db.sync_conflicts.where('status').equals('open').toArray(),
    [],
    [],
  );
  const [busyId, setBusyId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [manualEdits, setManualEdits] = useState<Record<string, Record<string, string>>>({});

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const getChangedFields = (c: LocalSyncConflict): string[] => {
    const keys = new Set([
      ...Object.keys(c.local_payload ?? {}),
      ...Object.keys(c.server_payload ?? {}),
    ]);
    return [...keys].filter((k) => {
      if (IGNORED_DIFF_KEYS.has(k)) return false;
      return JSON.stringify(c.local_payload?.[k]) !== JSON.stringify(c.server_payload?.[k]);
    });
  };

  const handleResolve = async (
    c: LocalSyncConflict,
    resolution: 'keep_local' | 'keep_server' | 'manual_merge',
  ) => {
    setBusyId(c.id);
    setMessage(null);
    try {
      let mergedPayload: Record<string, unknown> | undefined;
      if (resolution === 'manual_merge') {
        mergedPayload = { ...c.server_payload, ...(manualEdits[c.id] ?? {}) };
      }
      const res = await resolveConflictOnServer(c, resolution, mergedPayload);
      if (res.status === 'conflict') {
        setMessage('This item was updated again on the server. Review the new conflict below.');
      } else if (res.status === 'already_resolved') {
        setMessage('This conflict was already resolved on another device.');
      } else {
        setMessage('Conflict resolved and synced.');
      }
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Unable to resolve conflict right now.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Sync Conflict Resolver"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-2xl border border-[#303949] bg-[#202633]">
        <div className="flex items-center justify-between border-b border-[#303949] px-5 py-4">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-[#F59E0B]" />
            <h2 className="text-base font-semibold">Sync Conflict Resolver</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close conflict resolver"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#272E3E] hover:text-[#F1F5F9]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {message && (
            <div className="rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-3 py-2 text-xs text-[#F59E0B]">
              {message}
            </div>
          )}

          {conflicts.length === 0 ? (
            <div className="flex flex-col items-center py-8 text-center text-sm text-[#94A3B8]">
              <Check className="mb-2 h-6 w-6 text-[#10B981]" />
              <span>All sync conflicts are resolved.</span>
            </div>
          ) : (
            conflicts.map((c) => {
              const fields = getChangedFields(c);
              return (
                <div
                  key={c.id}
                  className="space-y-3 rounded-xl border border-[#303949] bg-[#151922] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-[#F1F5F9]">
                      {c.entity_type} · <code className="font-mono text-[#94A3B8]">{c.entity_id.slice(0, 8)}</code>
                    </span>
                    <span className="text-[#94A3B8]">
                      Base v{c.local_base_version} vs Server v{c.server_version}
                    </span>
                  </div>

                  <div className="space-y-2">
                    {fields.map((field) => {
                      const localVal = String(c.local_payload?.[field] ?? '');
                      const serverVal = String(c.server_payload?.[field] ?? '');
                      const draftVal = manualEdits[c.id]?.[field] ?? localVal;
                      return (
                        <div key={field} className="grid gap-2 rounded-lg border border-[#303949] p-3 md:grid-cols-3">
                          <div>
                            <p className="text-[11px] uppercase text-[#94A3B8]">{field} (Local)</p>
                            <p className="mt-1 break-words font-mono text-xs text-[#F59E0B]">{localVal || '—'}</p>
                          </div>
                          <div>
                            <p className="text-[11px] uppercase text-[#94A3B8]">{field} (Server)</p>
                            <p className="mt-1 break-words font-mono text-xs text-[#3B82F6]">{serverVal || '—'}</p>
                          </div>
                          <div>
                            <p className="text-[11px] uppercase text-[#94A3B8]">Manual Merge</p>
                            <input
                              type="text"
                              value={draftVal}
                              onChange={(e) =>
                                setManualEdits((prev) => ({
                                  ...prev,
                                  [c.id]: { ...(prev[c.id] ?? {}), [field]: e.target.value },
                                }))
                              }
                              className="mt-1 w-full rounded border border-[#303949] bg-[#202633] px-2 py-1 text-xs text-[#F1F5F9]"
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busyId === c.id}
                      onClick={() => void handleResolve(c, 'keep_local')}
                      className="rounded-lg bg-[#F59E0B] px-3 py-1.5 text-xs font-semibold text-[#151922] hover:bg-[#D97706] disabled:opacity-50"
                    >
                      Keep My Local Version
                    </button>
                    <button
                      type="button"
                      disabled={busyId === c.id}
                      onClick={() => void handleResolve(c, 'keep_server')}
                      className="rounded-lg border border-[#303949] bg-[#202633] px-3 py-1.5 text-xs text-[#F1F5F9] hover:bg-[#272E3E] disabled:opacity-50"
                    >
                      Use Server Version
                    </button>
                    <button
                      type="button"
                      disabled={busyId === c.id}
                      onClick={() => void handleResolve(c, 'manual_merge')}
                      className="rounded-lg border border-[#3B82F6]/50 bg-[#3B82F6]/15 px-3 py-1.5 text-xs font-medium text-[#93C5FD] hover:bg-[#3B82F6]/25 disabled:opacity-50"
                    >
                      Save Manual Merge
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
