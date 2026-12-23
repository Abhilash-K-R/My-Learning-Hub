import { useEffect, useState } from 'react';
import { AppShell } from './layouts/AppShell.tsx';
import { DashboardPage } from './pages/DashboardPage.tsx';

export type NavKey =
  | 'dashboard'
  | 'resources'
  | 'roadmaps'
  | 'conversations'
  | 'accounts'
  | 'tasks'
  | 'projects'
  | 'reminders'
  | 'focus'
  | 'activity'
  | 'reviews'
  | 'recycle-bin'
  | 'backup';

export default function App() {
  const [activeNav, setActiveNav] = useState<NavKey>('dashboard');
  const [apiStatus, setApiStatus] = useState<'checking' | 'online' | 'offline'>('checking');

  useEffect(() => {
    let cancelled = false;
    fetch('/api/health')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error('non-ok'))))
      .then(() => {
        if (!cancelled) setApiStatus('online');
      })
      .catch(() => {
        if (!cancelled) setApiStatus('offline');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppShell activeNav={activeNav} onSelectNav={setActiveNav} apiStatus={apiStatus}>
      <DashboardPage activeNav={activeNav} apiStatus={apiStatus} />
    </AppShell>
  );
}
