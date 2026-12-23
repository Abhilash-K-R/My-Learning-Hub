import { useEffect, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../database/db.ts';
import { runSyncCycle } from '../sync/syncEngine.ts';

export function useSyncStatus() {
  const [online, setOnline] = useState(() => navigator.onLine);

  useEffect(() => {
    const handleOnline = () => {
      setOnline(true);
      void runSyncCycle();
    };
    const handleOffline = () => setOnline(false);

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  const pendingCount = useLiveQuery(
    () => db.sync_outbox.where('status').equals('pending').count(),
    [],
    0,
  );
  const failedCount = useLiveQuery(
    () => db.sync_outbox.where('status').equals('failed').count(),
    [],
    0,
  );
  const conflictCount = useLiveQuery(
    () => db.sync_conflicts.where('status').equals('open').count(),
    [],
    0,
  );
  const lastSyncedAt = useLiveQuery(async () => {
    const entry = await db.sync_meta.get('last_synced_at');
    return typeof entry?.value === 'string' ? entry.value : null;
  }, [], null);

  return {
    online,
    pendingCount,
    failedCount,
    conflictCount,
    lastSyncedAt,
    syncNow: () => void runSyncCycle(),
  };
}
