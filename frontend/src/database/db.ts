import Dexie, { type Table } from 'dexie';

export type SyncStatus = 'synced' | 'pending' | 'conflict' | 'failed';
export type SyncOperationType = 'create' | 'update' | 'delete' | 'restore';

export interface LocalEntityBase {
  id: string;
  version: number;
  sync_seq?: number;
  created_at?: string;
  updated_at?: string;
  deleted_at?: string | null;
  sync_status: SyncStatus;
  [key: string]: unknown;
}

export interface OutboxItem {
  seq?: number;
  idempotency_key: string;
  entity_type: string;
  entity_id: string;
  operation_type: SyncOperationType;
  base_version: number | null;
  payload: Record<string, unknown>;
  created_at: string;
  attempt_count: number;
  last_error: string | null;
  status: 'pending' | 'sending' | 'failed' | 'conflict';
  next_retry_at: string | null;
}

export interface LocalSyncConflict {
  id: string; // Matches authoritative server `conflict_id` UUID
  device_id: string;
  idempotency_key: string;
  resolution_idempotency_key: string | null;
  entity_type: string;
  entity_id: string;
  local_base_version: number;
  server_version: number;
  local_payload: Record<string, unknown>;
  server_payload: Record<string, unknown>;
  status: 'open' | 'resolved';
  resolution: string | null;
  detected_at: string;
  resolved_at: string | null;
}

export interface SyncMetaEntry {
  key: string;
  value: string | number | null;
}

/**
 * IndexedDB mirror via Dexie.js.
 * - Uses single UUID `id` PKs across all mutable & join tables (unlink/relink safe).
 * - NEVER stores authentication tokens or session cookies.
 */
export class LearningHubDB extends Dexie {
  accounts!: Table<LocalEntityBase, string>;
  learning_tracks!: Table<LocalEntityBase, string>;
  roadmap_topics!: Table<LocalEntityBase, string>;
  learning_resources!: Table<LocalEntityBase, string>;
  ai_conversations!: Table<LocalEntityBase, string>;
  projects!: Table<LocalEntityBase, string>;
  tasks!: Table<LocalEntityBase, string>;
  reminders!: Table<LocalEntityBase, string>;
  weekly_reviews!: Table<LocalEntityBase, string>;
  focus_sessions!: Table<LocalEntityBase, string>;
  deleted_items!: Table<Record<string, unknown> & { id: string }, string>;

  track_resources!: Table<LocalEntityBase, string>;
  track_conversations!: Table<LocalEntityBase, string>;
  track_projects!: Table<LocalEntityBase, string>;
  project_resources!: Table<LocalEntityBase, string>;
  project_conversations!: Table<LocalEntityBase, string>;
  resource_accounts!: Table<LocalEntityBase, string>;
  task_links!: Table<LocalEntityBase, string>;

  activity_logs!: Table<Record<string, unknown> & { id: string }, string>;
  notification_logs!: Table<Record<string, unknown> & { id: string }, string>;

  sync_conflicts!: Table<LocalSyncConflict, string>;
  sync_outbox!: Table<OutboxItem, string>;
  sync_meta!: Table<SyncMetaEntry, string>;

  constructor() {
    super('my_learning_hub_v1');

    this.version(1).stores({
      accounts: 'id, category, purpose_label, deleted_at, sync_status',
      learning_tracks: 'id, status, sort_order, deleted_at, sync_status',
      roadmap_topics: 'id, track_id, parent_topic_id, status, sort_order, deleted_at, sync_status',
      learning_resources: 'id, status, resource_type, category, last_studied_at, deleted_at, sync_status',
      ai_conversations: 'id, platform, account_id, status, last_activity_at, deleted_at, sync_status',
      projects: 'id, status, deleted_at, sync_status',
      tasks: 'id, status, priority, due_at, deleted_at, sync_status',
      reminders: 'id, status, remind_at, task_id, resource_id, deleted_at, sync_status',
      weekly_reviews: 'id, week_start_date, deleted_at, sync_status',
      focus_sessions: 'id, status, resource_id, task_id, started_at, deleted_at, sync_status',
      deleted_items: 'id, [entity_type+entity_id], purge_after',

      track_resources: 'id, track_id, resource_id, deleted_at, sync_status',
      track_conversations: 'id, track_id, conversation_id, deleted_at, sync_status',
      track_projects: 'id, track_id, project_id, deleted_at, sync_status',
      project_resources: 'id, project_id, resource_id, deleted_at, sync_status',
      project_conversations: 'id, project_id, conversation_id, deleted_at, sync_status',
      resource_accounts: 'id, resource_id, account_id, deleted_at, sync_status',
      task_links: 'id, task_id, resource_id, project_id, track_id, conversation_id, topic_id, deleted_at, sync_status',

      activity_logs: 'id, entity_type, entity_id, occurred_at',
      notification_logs: 'id, reminder_id, sent_at',

      sync_conflicts: 'id, entity_type, entity_id, idempotency_key, status, detected_at, resolved_at',
      sync_outbox: 'idempotency_key, seq, entity_type, entity_id, status, next_retry_at',
      sync_meta: 'key',
    });
  }
}

export const db = new LearningHubDB();

export const MUTABLE_STORE_NAMES = new Set([
  'accounts',
  'learning_tracks',
  'roadmap_topics',
  'learning_resources',
  'ai_conversations',
  'projects',
  'tasks',
  'reminders',
  'weekly_reviews',
  'focus_sessions',
  'track_resources',
  'track_conversations',
  'track_projects',
  'project_resources',
  'project_conversations',
  'resource_accounts',
  'task_links',
]);

export async function clearLocalWorkspace(): Promise<void> {
  await db.transaction('rw', db.tables, async () => {
    for (const table of db.tables) {
      await table.clear();
    }
  });
}

export async function getOrCreateDeviceId(): Promise<string> {
  const existing = await db.sync_meta.get('device_id');
  if (existing && typeof existing.value === 'string') return existing.value;
  const deviceId = crypto.randomUUID();
  await db.sync_meta.put({ key: 'device_id', value: deviceId });
  return deviceId;
}

export async function getLastPullCursor(): Promise<number> {
  const entry = await db.sync_meta.get('last_pull_cursor');
  return typeof entry?.value === 'number' ? entry.value : 0;
}

export async function getLastSyncedAt(): Promise<string | null> {
  const entry = await db.sync_meta.get('last_synced_at');
  return typeof entry?.value === 'string' ? entry.value : null;
}
