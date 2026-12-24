import { useCallback, useEffect, useState } from 'react';
import { ToastProvider } from './components/ui/ToastProvider.tsx';
import { clearLocalWorkspace, db } from './database/db.ts';
import { AppShell } from './layouts/AppShell.tsx';
import { AccountsPage } from './pages/AccountsPage.tsx';
import { ActivityPage } from './pages/ActivityPage.tsx';
import { BackupSettingsPage } from './pages/BackupSettingsPage.tsx';
import { ConversationsPage } from './pages/ConversationsPage.tsx';
import { DashboardPage } from './pages/DashboardPage.tsx';
import { FocusModePage } from './pages/FocusModePage.tsx';
import { LoginPage } from './pages/LoginPage.tsx';
import { ProjectsPage } from './pages/ProjectsPage.tsx';
import { RecycleBinPage } from './pages/RecycleBinPage.tsx';
import { RemindersPage } from './pages/RemindersPage.tsx';
import { ResourcesPage } from './pages/ResourcesPage.tsx';
import { RoadmapsPage } from './pages/RoadmapsPage.tsx';
import { TasksPage } from './pages/TasksPage.tsx';
import { WeeklyReviewPage } from './pages/WeeklyReviewPage.tsx';
import { ApiError, type UserProfile, fetchCurrentUser, logoutOnline } from './services/auth.ts';
import { runSyncCycle } from './sync/syncEngine.ts';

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

type AuthState =
  | { kind: 'loading' }
  | { kind: 'unauthenticated'; sessionExpired: boolean; error: string | null }
  | { kind: 'authenticated'; user: UserProfile };

export default function App() {
  const [activeNav, setActiveNav] = useState<NavKey>('dashboard');
  const [apiStatus, setApiStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [auth, setAuth] = useState<AuthState>({ kind: 'loading' });
  const [logoutMessage, setLogoutMessage] = useState<string | null>(null);
  const [focusPreset, setFocusPreset] = useState<{
    resourceId?: string;
    taskId?: string;
    title?: string;
  } | null>(null);

  const checkSession = useCallback(async () => {
    setAuth({ kind: 'loading' });
    setApiStatus('checking');
    try {
      const user = await fetchCurrentUser();
      // Guard against account switching on the same browser profile:
      // never expose a previous user's cached IndexedDB workspace.
      const prevOwner = await db.sync_meta.get('owner_user_id');
      if (prevOwner && prevOwner.value && prevOwner.value !== user.id) {
        await clearLocalWorkspace();
      }
      await db.sync_meta.put({ key: 'owner_user_id', value: user.id });
      setApiStatus('online');
      setAuth({ kind: 'authenticated', user });
      void runSyncCycle();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          setApiStatus('online');
          setAuth({
            kind: 'unauthenticated',
            sessionExpired: err.message.toLowerCase().includes('expired'),
            error: null,
          });
          return;
        }
        if (err.status === 403) {
          setApiStatus('online');
          setAuth({ kind: 'unauthenticated', sessionExpired: false, error: err.message });
          return;
        }
        setApiStatus('offline');
        setAuth({
          kind: 'unauthenticated',
          sessionExpired: false,
          error: err.message,
        });
        return;
      }
      setApiStatus('offline');
      setAuth({
        kind: 'unauthenticated',
        sessionExpired: false,
        error: 'Unable to reach the backend server right now.',
      });
    }
  }, []);

  useEffect(() => {
    void checkSession();
  }, [checkSession]);

  const handleLogout = useCallback(async () => {
    setLogoutMessage(null);
    if (!navigator.onLine) {
      await clearLocalWorkspace();
      setLogoutMessage(
        'Offline sign-out: local IndexedDB data cleared on this device. Server-side session revocation could not be confirmed while offline.',
      );
      setAuth({ kind: 'unauthenticated', sessionExpired: false, error: null });
      return;
    }
    try {
      await logoutOnline();
      await clearLocalWorkspace();
      setAuth({ kind: 'unauthenticated', sessionExpired: false, error: null });
    } catch (err) {
      await clearLocalWorkspace();
      const msg =
        err instanceof ApiError
          ? err.message
          : 'Could not confirm server revocation while offline.';
      setLogoutMessage(msg);
      setAuth({ kind: 'unauthenticated', sessionExpired: false, error: null });
    }
  }, []);

  const handleStartFocus = useCallback(
    (target: { resourceId?: string; taskId?: string; title?: string }) => {
      setFocusPreset(target);
      setActiveNav('focus');
    },
    [],
  );

  const renderPage = () => {
    switch (activeNav) {
      case 'dashboard':
        return <DashboardPage onNavigate={setActiveNav} onStartFocus={handleStartFocus} />;
      case 'resources':
        return <ResourcesPage onStartFocus={handleStartFocus} />;
      case 'roadmaps':
        return <RoadmapsPage />;
      case 'conversations':
        return <ConversationsPage />;
      case 'accounts':
        return <AccountsPage />;
      case 'tasks':
        return <TasksPage onStartFocus={handleStartFocus} />;
      case 'projects':
        return <ProjectsPage />;
      case 'reminders':
        return <RemindersPage />;
      case 'focus':
        return (
          <FocusModePage
            preset={focusPreset}
            onClearPreset={() => setFocusPreset(null)}
          />
        );
      case 'activity':
        return <ActivityPage />;
      case 'reviews':
        return <WeeklyReviewPage />;
      case 'recycle-bin':
        return <RecycleBinPage />;
      case 'backup':
        return <BackupSettingsPage />;
    }
  };

  if (auth.kind === 'loading') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#151922] text-sm text-[#94A3B8]">
        Checking authentication…
      </div>
    );
  }

  if (auth.kind === 'unauthenticated') {
    return (
      <LoginPage
        errorMessage={auth.error ?? logoutMessage}
        sessionExpired={auth.sessionExpired}
        onRetry={checkSession}
      />
    );
  }

  return (
    <ToastProvider>
      <AppShell
        activeNav={activeNav}
        onSelectNav={setActiveNav}
        apiStatus={apiStatus}
        userName={auth.user.full_name}
        onLogout={handleLogout}
      >
        {renderPage()}
      </AppShell>
    </ToastProvider>
  );
}
