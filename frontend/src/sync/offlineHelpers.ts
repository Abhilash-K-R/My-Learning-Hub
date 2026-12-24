import { type LocalEntityBase, db } from '../database/db.ts';
import { queueLocalMutation } from './syncEngine.ts';

/**
 * Offline-first CRUD helpers.
 * Every write saves immediately to Dexie.js + `sync_outbox` (K1) and triggers
 * `runSyncCycle()` automatically when online. Never blocks on the network.
 */

export async function createLocalRecord(
  entityType: string,
  payload: Record<string, unknown>,
  explicitId?: string,
): Promise<string> {
  const id = explicitId ?? crypto.randomUUID();
  const now = new Date().toISOString();
  await queueLocalMutation(
    entityType,
    id,
    'create',
    { ...payload, created_at: now, updated_at: now, deleted_at: null },
    null,
  );
  return id;
}

export async function updateLocalRecord(
  entityType: string,
  existing: LocalEntityBase,
  patch: Record<string, unknown>,
): Promise<void> {
  await queueLocalMutation(
    entityType,
    existing.id,
    'update',
    { ...patch, updated_at: new Date().toISOString() },
    existing.version ?? 1,
  );
}

export async function softDeleteLocalRecord(
  entityType: string,
  existing: LocalEntityBase,
): Promise<void> {
  await queueLocalMutation(
    entityType,
    existing.id,
    'delete',
    { deleted_at: new Date().toISOString() },
    existing.version ?? 1,
  );
}

export async function restoreLocalRecord(
  entityType: string,
  existing: LocalEntityBase,
): Promise<void> {
  await queueLocalMutation(
    entityType,
    existing.id,
    'restore',
    { deleted_at: null },
    existing.version ?? 1,
  );
}

export async function ensureJoinLink(
  joinType:
    | 'track_resources'
    | 'track_conversations'
    | 'track_projects'
    | 'project_resources'
    | 'project_conversations'
    | 'resource_accounts'
    | 'task_links',
  fields: Record<string, string>,
): Promise<void> {
  const table = db.table<LocalEntityBase, string>(joinType);
  const existing = await table
    .filter(
      (r) =>
        !r.deleted_at &&
        Object.entries(fields).every(([k, v]) => r[k] === v),
    )
    .first();
  if (existing) return;
  await createLocalRecord(joinType, fields);
}

export async function removeJoinLink(
  joinType:
    | 'track_resources'
    | 'track_conversations'
    | 'track_projects'
    | 'project_resources'
    | 'project_conversations'
    | 'resource_accounts'
    | 'task_links',
  linkRow: LocalEntityBase,
): Promise<void> {
  await softDeleteLocalRecord(joinType, linkRow);
}

export async function activeRows(tableName: string): Promise<LocalEntityBase[]> {
  const rows = await db.table<LocalEntityBase, string>(tableName).toArray();
  return rows.filter((r) => !r.deleted_at);
}
