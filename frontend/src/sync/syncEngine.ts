import {
  type LocalEntityBase,
  type LocalSyncConflict,
  MUTABLE_STORE_NAMES,
  type OutboxItem,
  type SyncOperationType,
  db,
  getLastPullCursor,
  getOrCreateDeviceId,
} from '../database/db.ts';
import { ApiError, apiFetch } from '../services/auth.ts';

interface SyncPushResultItem {
  idempotency_key: string;
  status: 'applied' | 'conflict' | 'rejected';
  resulting_version?: number | null;
  sync_seq?: number | null;
  record?: Record<string, unknown> | null;
  conflict_id?: string | null;
  server_version?: number | null;
  server_payload?: Record<string, unknown> | null;
  error?: { code: string; message: string } | null;
}

interface SyncPullResponse {
  changes: Array<{ entity_type: string; sync_seq: number; record: Record<string, unknown> }>;
  tombstones: Array<{ entity_type: string; entity_id: string; sync_seq: number }>;
  next_cursor: number;
  has_more: boolean;
}

const BACKOFF_MS = [2000, 5000, 15000, 30000, 60000, 300000];
const BATCH_SIZE = 50;

let syncInFlight = false;
let retryTimer: number | null = null;
const purgeWarnings: string[] = [];

export function getPurgeWarnings(): string[] {
  return [...purgeWarnings];
}

export function clearPurgeWarnings(): void {
  purgeWarnings.length = 0;
}

function getNextBackoffMs(attemptCount: number): number {
  return BACKOFF_MS[Math.min(attemptCount, BACKOFF_MS.length - 1)];
}

/**
 * Transactional local write: saves record immediately in IndexedDB and appends
 * an idempotent mutation (K1) to `sync_outbox`. Never waits on the network.
 */
export async function queueLocalMutation(
  entityType: string,
  entityId: string,
  operationType: SyncOperationType,
  payload: Record<string, unknown>,
  baseVersion: number | null,
): Promise<string> {
  if (!MUTABLE_STORE_NAMES.has(entityType)) {
    throw new Error(`Unsupported local entity store: ${entityType}`);
  }
  const idempotencyKey = crypto.randomUUID();
  const nowIso = new Date().toISOString();
  const store = db.table<LocalEntityBase, string>(entityType);

  await db.transaction('rw', store, db.sync_outbox, async () => {
    const existing = await store.get(entityId);
    const nextRecord: LocalEntityBase = {
      ...(existing ?? {}),
      ...payload,
      id: entityId,
      version: baseVersion ?? existing?.version ?? 1,
      updated_at: nowIso,
      deleted_at:
        operationType === 'delete'
          ? nowIso
          : operationType === 'restore'
            ? null
            : (existing?.deleted_at ?? null),
      sync_status: 'pending',
    };
    await store.put(nextRecord);

    const lastOutbox = await db.sync_outbox.orderBy('seq').last();
    const nextSeq = (lastOutbox?.seq ?? 0) + 1;

    await db.sync_outbox.put({
      seq: nextSeq,
      idempotency_key: idempotencyKey,
      entity_type: entityType,
      entity_id: entityId,
      operation_type: operationType,
      base_version: operationType === 'create' ? null : (baseVersion ?? existing?.version ?? 1),
      payload,
      created_at: nowIso,
      attempt_count: 0,
      last_error: null,
      status: 'pending',
      next_retry_at: null,
    });
  });

  if (navigator.onLine) {
    void runSyncCycle();
  }
  return idempotencyKey;
}

async function pushOutboxBatch(): Promise<{ pausedForAuth: boolean; hadTransientError: boolean }> {
  const nowIso = new Date().toISOString();
  const pending = await db.sync_outbox
    .orderBy('seq')
    .filter((item) => item.status === 'pending' && (!item.next_retry_at || item.next_retry_at <= nowIso))
    .limit(BATCH_SIZE)
    .toArray();

  if (pending.length === 0) return { pausedForAuth: false, hadTransientError: false };

  const deviceId = await getOrCreateDeviceId();

  try {
    const resp = await apiFetch<{ results: SyncPushResultItem[] }>('/sync/push', {
      method: 'POST',
      headers: { 'X-Device-Id': deviceId },
      body: JSON.stringify({
        device_id: deviceId,
        operations: pending.map((op) => ({
          idempotency_key: op.idempotency_key,
          entity_type: op.entity_type,
          entity_id: op.entity_id,
          operation_type: op.operation_type,
          base_version: op.base_version,
          payload: op.payload,
        })),
      }),
    });

    const opByKey = new Map<string, OutboxItem>(pending.map((p) => [p.idempotency_key, p]));

    for (const item of resp.results) {
      const outbox = opByKey.get(item.idempotency_key);
      if (!outbox) continue;

      const store = MUTABLE_STORE_NAMES.has(outbox.entity_type)
        ? db.table<LocalEntityBase, string>(outbox.entity_type)
        : null;

      await db.transaction(
        'rw',
        store ? [db.sync_outbox, db.sync_conflicts, store] : [db.sync_outbox, db.sync_conflicts],
        async () => {
          if (item.status === 'applied') {
            if (store && item.record) {
              await store.put({
                ...(item.record as LocalEntityBase),
                id: outbox.entity_id,
                version: item.resulting_version ?? (item.record.version as number) ?? 1,
                sync_seq: item.sync_seq ?? undefined,
                sync_status: 'synced',
              });
            }
            // Remove K1 from outbox on success
            await db.sync_outbox.delete(outbox.idempotency_key);
          } else if (item.status === 'conflict') {
            // Stop retrying K1 and record authoritative conflict C1 locally
            await db.sync_outbox.update(outbox.idempotency_key, {
              status: 'conflict',
              last_error: 'Version conflict — review in Conflict Resolver.',
            });
            if (store) {
              await store.update(outbox.entity_id, { sync_status: 'conflict' });
            }
            if (item.conflict_id && item.server_payload && item.server_version != null) {
              await db.sync_conflicts.put({
                id: item.conflict_id,
                device_id: deviceId,
                idempotency_key: outbox.idempotency_key,
                resolution_idempotency_key: null,
                entity_type: outbox.entity_type,
                entity_id: outbox.entity_id,
                local_base_version: outbox.base_version ?? 0,
                server_version: item.server_version,
                local_payload: outbox.payload,
                server_payload: item.server_payload,
                status: 'open',
                resolution: null,
                detected_at: new Date().toISOString(),
                resolved_at: null,
              });
            }
          } else {
            // Permanent validation/integrity error — keep in outbox for user inspection
            await db.sync_outbox.update(outbox.idempotency_key, {
              status: 'failed',
              last_error: item.error?.message ?? 'Rejected by server.',
            });
            if (store) {
              await store.update(outbox.entity_id, { sync_status: 'failed' });
            }
          }
        },
      );
    }

    return { pausedForAuth: false, hadTransientError: false };
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      // Session expired: pause sync, keep every pending outbox op intact!
      return { pausedForAuth: true, hadTransientError: false };
    }
    const errMsg = err instanceof Error ? err.message : 'Network error during sync push';
    for (const op of pending) {
      const nextAttempt = op.attempt_count + 1;
      await db.sync_outbox.update(op.idempotency_key, {
        attempt_count: nextAttempt,
        last_error: errMsg,
        next_retry_at: new Date(Date.now() + getNextBackoffMs(nextAttempt)).toISOString(),
      });
    }
    return { pausedForAuth: false, hadTransientError: true };
  }
}

async function pullIncrementalChanges(): Promise<void> {
  let cursor = await getLastPullCursor();
  let hasMore = true;

  while (hasMore) {
    const page = await apiFetch<SyncPullResponse>(`/sync/pull?cursor=${cursor}&limit=200`);

    // Apply all changes + tombstones atomically BEFORE advancing last_pull_cursor.
    await db.transaction('rw', db.tables, async () => {
      const pendingOps = await db.sync_outbox
        .filter((o) => o.status === 'pending' || o.status === 'conflict' || o.status === 'failed')
        .toArray();
      const protectedKeys = new Set(pendingOps.map((o) => `${o.entity_type}:${o.entity_id}`));

      for (const change of page.changes) {
        const recId = String(change.record.id ?? '');
        if (!recId) continue;
        if (protectedKeys.has(`${change.entity_type}:${recId}`)) continue;
        if (!db.tables.some((t) => t.name === change.entity_type)) continue;
        const table = db.table(change.entity_type);
        await table.put({
          ...change.record,
          ...(MUTABLE_STORE_NAMES.has(change.entity_type) ? { sync_status: 'synced' } : {}),
        });
      }

      for (const tomb of page.tombstones) {
        const key = `${tomb.entity_type}:${tomb.entity_id}`;
        if (protectedKeys.has(key)) {
          purgeWarnings.push(
            `A record (${tomb.entity_type}) was purged on another device while you had unsynced local changes.`,
          );
          continue;
        }
        if (!db.tables.some((t) => t.name === tomb.entity_type)) continue;
        await db.table(tomb.entity_type).delete(tomb.entity_id);
      }

      await db.sync_meta.put({ key: 'last_pull_cursor', value: page.next_cursor });
      await db.sync_meta.put({ key: 'last_synced_at', value: new Date().toISOString() });
    });

    cursor = page.next_cursor;
    hasMore = page.has_more;
  }
}

async function refreshServerConflicts(): Promise<void> {
  const openServer = await apiFetch<LocalSyncConflict[]>('/sync/conflicts?status=open');
  const openIds = new Set(openServer.map((c) => c.id));

  await db.transaction('rw', db.sync_conflicts, async () => {
    for (const srv of openServer) {
      await db.sync_conflicts.put(srv);
    }
    const localOpen = await db.sync_conflicts.where('status').equals('open').toArray();
    for (const loc of localOpen) {
      if (!openIds.has(loc.id)) {
        await db.sync_conflicts.update(loc.id, {
          status: 'resolved',
          resolved_at: new Date().toISOString(),
        });
      }
    }
  });
}

export async function runSyncCycle(): Promise<void> {
  if (syncInFlight || !navigator.onLine) return;
  syncInFlight = true;
  if (retryTimer != null) {
    window.clearTimeout(retryTimer);
    retryTimer = null;
  }

  try {
    const { pausedForAuth, hadTransientError } = await pushOutboxBatch();
    if (pausedForAuth) return;
    if (hadTransientError) {
      retryTimer = window.setTimeout(() => void runSyncCycle(), 15000);
      return;
    }
    await pullIncrementalChanges();
    await refreshServerConflicts();
  } catch {
    retryTimer = window.setTimeout(() => void runSyncCycle(), 15000);
  } finally {
    syncInFlight = false;
  }
}

export async function retryFailedOutboxItem(idempotencyKey: string): Promise<void> {
  await db.sync_outbox.update(idempotencyKey, {
    status: 'pending',
    attempt_count: 0,
    last_error: null,
    next_retry_at: null,
  });
  void runSyncCycle();
}

export async function resolveConflictOnServer(
  conflict: LocalSyncConflict,
  resolution: 'keep_local' | 'keep_server' | 'manual_merge',
  mergedPayload?: Record<string, unknown>,
): Promise<{ status: string; conflict_id?: string }> {
  const deviceId = await getOrCreateDeviceId();
  // Always generate a BRAND-NEW idempotency key K2 (never reuse K1!)
  const resolutionKey = crypto.randomUUID();
  const payload =
    resolution === 'keep_local'
      ? conflict.local_payload
      : resolution === 'manual_merge'
        ? mergedPayload
        : undefined;

  const result = await apiFetch<{
    status: string;
    conflict_id?: string;
    server_version?: number;
    server_payload?: Record<string, unknown>;
    record?: Record<string, unknown>;
  }>(`/sync/conflicts/${conflict.id}/resolve`, {
    method: 'POST',
    body: JSON.stringify({
      idempotency_key: resolutionKey,
      base_version: conflict.server_version,
      resolution,
      merged_payload: payload,
      device_id: deviceId,
    }),
  });

  await db.transaction(
    'rw',
    [db.sync_conflicts, db.sync_outbox, db.table(conflict.entity_type)],
    async () => {
      if (result.status === 'resolved' || result.status === 'already_resolved') {
        await db.sync_conflicts.update(conflict.id, {
          status: 'resolved',
          resolution,
          resolution_idempotency_key: resolutionKey,
          resolved_at: new Date().toISOString(),
        });
        await db.sync_outbox.delete(conflict.idempotency_key);
        if (result.record) {
          await db.table(conflict.entity_type).put({
            ...result.record,
            sync_status: 'synced',
          });
        }
      } else if (result.status === 'conflict' && result.conflict_id && result.server_payload) {
        // Stale again: C1 superseded, new open C2 stored
        await db.sync_conflicts.update(conflict.id, {
          status: 'resolved',
          resolution: 'superseded',
          resolution_idempotency_key: resolutionKey,
          resolved_at: new Date().toISOString(),
        });
        await db.sync_conflicts.put({
          id: result.conflict_id,
          device_id: deviceId,
          idempotency_key: resolutionKey,
          resolution_idempotency_key: null,
          entity_type: conflict.entity_type,
          entity_id: conflict.entity_id,
          local_base_version: conflict.server_version,
          server_version: result.server_version ?? conflict.server_version,
          local_payload: payload ?? conflict.local_payload,
          server_payload: result.server_payload,
          status: 'open',
          resolution: null,
          detected_at: new Date().toISOString(),
          resolved_at: null,
        });
      }
    },
  );

  return result;
}
