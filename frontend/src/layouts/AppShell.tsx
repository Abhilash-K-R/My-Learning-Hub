import { type ReactNode, useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  BookOpen,
  Bot,
  CalendarCheck,
  CheckSquare,
  FolderKanban,
  HardDriveDownload,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Map,
  Menu,
  RefreshCw,
  Search,
  Timer,
  Trash2,
  X,
} from 'lucide-react';
import type { NavKey } from '../App.tsx';
import { ConflictResolverModal } from '../components/ConflictResolverModal.tsx';
import { UniversalSearchModal } from '../components/UniversalSearchModal.tsx';
import { useSyncStatus } from '../hooks/useSyncStatus.ts';

interface NavItem {
  key: NavKey;
  label: string;
  icon: typeof LayoutDashboard;
  group: 'Overview' | 'Learning' | 'Productivity' | 'Insights' | 'System';
}

const NAV_ITEMS: NavItem[] = [
  { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, group: 'Overview' },
  { key: 'resources', label: 'Resources', icon: BookOpen, group: 'Learning' },
  { key: 'roadmaps', label: 'Roadmaps', icon: Map, group: 'Learning' },
  { key: 'conversations', label: 'AI Chats', icon: Bot, group: 'Learning' },
  { key: 'accounts', label: 'Accounts', icon: KeyRound, group: 'Learning' },
  { key: 'tasks', label: 'Tasks', icon: CheckSquare, group: 'Productivity' },
  { key: 'projects', label: 'Projects', icon: FolderKanban, group: 'Productivity' },
  { key: 'reminders', label: 'Reminders', icon: Bell, group: 'Productivity' },
  { key: 'focus', label: 'Focus Mode', icon: Timer, group: 'Productivity' },
  { key: 'activity', label: 'Activity', icon: Activity, group: 'Insights' },
  { key: 'reviews', label: 'Weekly Review', icon: CalendarCheck, group: 'Insights' },
  { key: 'recycle-bin', label: 'Recycle Bin', icon: Trash2, group: 'System' },
  { key: 'backup', label: 'Backup & Settings', icon: HardDriveDownload, group: 'System' },
];

const GROUPS: NavItem['group'][] = ['Overview', 'Learning', 'Productivity', 'Insights', 'System'];

const MOBILE_PRIMARY: NavKey[] = ['dashboard', 'resources', 'tasks', 'focus'];

interface AppShellProps {
  activeNav: NavKey;
  onSelectNav: (key: NavKey) => void;
  apiStatus: 'checking' | 'online' | 'offline';
  userName: string;
  onLogout: () => void;
  children: ReactNode;
}

export function AppShell({
  activeNav,
  onSelectNav,
  apiStatus,
  userName,
  onLogout,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [conflictsOpen, setConflictsOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const { online, pendingCount, failedCount, conflictCount, lastSyncedAt, syncNow } =
    useSyncStatus();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const statusMeta = !online
    ? { dot: 'bg-[#94A3B8]', text: pendingCount > 0 ? `Offline · ${pendingCount} pending` : 'Offline' }
    : conflictCount > 0
      ? { dot: 'bg-[#F59E0B]', text: `Conflict (${conflictCount})` }
      : failedCount > 0
        ? { dot: 'bg-[#EF4444]', text: `Failed (${failedCount})` }
        : pendingCount > 0
          ? { dot: 'bg-[#3B82F6]', text: `Pending (${pendingCount})` }
          : apiStatus === 'online'
            ? { dot: 'bg-[#10B981]', text: 'Synced' }
            : apiStatus === 'checking'
              ? { dot: 'bg-[#F59E0B]', text: 'Checking…' }
              : { dot: 'bg-[#94A3B8]', text: 'Local Shell' };

  return (
    <div className="flex min-h-screen bg-[#151922] text-[#F1F5F9]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-[#303949] bg-[#202633] lg:flex">
        <div className="flex h-14 items-center gap-2.5 border-b border-[#303949] px-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#F59E0B] bg-[#151922] font-bold text-[#F59E0B]">
            M
          </div>
          <span className="text-sm font-semibold tracking-tight">My Learning Hub</span>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {GROUPS.map((group) => (
            <div key={group}>
              <p className="mb-1.5 px-2 text-[11px] font-medium uppercase tracking-wider text-[#94A3B8]">
                {group}
              </p>
              <div className="space-y-0.5">
                {NAV_ITEMS.filter((i) => i.group === group).map((item) => {
                  const Icon = item.icon;
                  const active = activeNav === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => onSelectNav(item.key)}
                      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition-colors ${
                        active
                          ? 'bg-[#F59E0B]/15 font-medium text-[#F59E0B]'
                          : 'text-[#94A3B8] hover:bg-[#272E3E] hover:text-[#F1F5F9]'
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-[#303949] bg-[#151922]/95 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-2 lg:hidden">
            <div className="flex h-7 w-7 items-center justify-center rounded-md border border-[#F59E0B] bg-[#202633] text-xs font-bold text-[#F59E0B]">
              M
            </div>
            <span className="text-sm font-semibold">My Learning Hub</span>
          </div>

          <button
            type="button"
            onClick={() => setSearchOpen(true)}
            className="hidden max-w-md flex-1 items-center justify-between gap-2 rounded-lg border border-[#303949] bg-[#202633] px-3 py-1.5 text-sm text-[#94A3B8] transition-colors hover:border-[#F59E0B]/50 hover:text-[#F1F5F9] lg:flex"
          >
            <span className="flex items-center gap-2">
              <Search className="h-4 w-4" />
              <span>Universal Search across all 11 modules…</span>
            </span>
            <kbd className="rounded border border-[#303949] bg-[#151922] px-1.5 py-0.5 font-mono text-[10px]">
              Ctrl+K
            </kbd>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label="Open Universal Search"
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#303949] bg-[#202633] text-[#94A3B8] hover:text-[#F1F5F9] lg:hidden"
            >
              <Search className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => (conflictCount > 0 ? setConflictsOpen(true) : syncNow())}
              title={
                lastSyncedAt
                  ? `Last synced: ${new Date(lastSyncedAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}`
                  : 'Click to sync now'
              }
              className="inline-flex items-center gap-2 rounded-full border border-[#303949] bg-[#202633] px-3 py-1 text-xs text-[#F1F5F9] transition-colors hover:bg-[#272E3E]"
            >
              <span className={`h-2 w-2 rounded-full ${statusMeta.dot}`} />
              <span>{statusMeta.text}</span>
              <RefreshCw className="h-3 w-3 text-[#94A3B8]" />
            </button>
            <span className="hidden text-xs text-[#94A3B8] sm:inline">{userName}</span>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#303949] bg-[#202633] px-2.5 py-1 text-xs text-[#94A3B8] transition-colors hover:bg-[#272E3E] hover:text-[#F1F5F9]"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </header>

        {!online && (
          <div className="border-b border-[#303949] bg-[#202633] px-4 py-2 text-xs text-[#F59E0B] lg:px-6">
            Offline mode — changes are saved safely in this device&apos;s IndexedDB and will sync automatically when you reconnect.
          </div>
        )}

        {online && conflictCount > 0 && (
          <div className="flex items-center justify-between border-b border-[#F59E0B]/30 bg-[#F59E0B]/10 px-4 py-2 text-xs text-[#F59E0B] lg:px-6">
            <span>{conflictCount} sync conflict(s) need your review before overwriting data.</span>
            <button
              type="button"
              onClick={() => setConflictsOpen(true)}
              className="rounded border border-[#F59E0B]/50 px-2 py-0.5 font-medium hover:bg-[#F59E0B]/20"
            >
              Resolve
            </button>
          </div>
        )}

        <main className="flex-1 p-4 pb-24 lg:p-6 lg:pb-6">{children}</main>
        <ConflictResolverModal open={conflictsOpen} onClose={() => setConflictsOpen(false)} />
        <UniversalSearchModal
          open={searchOpen}
          onClose={() => setSearchOpen(false)}
          onSelectNav={onSelectNav}
        />
      </div>

      {/* Mobile Bottom Nav */}
      <nav className="fixed inset-x-0 bottom-0 z-30 flex h-16 items-center justify-around border-t border-[#303949] bg-[#202633] lg:hidden">
        {NAV_ITEMS.filter((i) => MOBILE_PRIMARY.includes(i.key)).map((item) => {
          const Icon = item.icon;
          const active = activeNav === item.key;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => onSelectNav(item.key)}
              className={`flex min-h-[44px] min-w-[44px] flex-col items-center justify-center gap-1 rounded-lg px-2 text-[11px] ${
                active ? 'text-[#F59E0B]' : 'text-[#94A3B8]'
              }`}
            >
              <Icon className="h-5 w-5" />
              <span>{item.label}</span>
            </button>
          );
        })}
        <button
          type="button"
          onClick={() => setDrawerOpen(true)}
          className="flex min-h-[44px] min-w-[44px] flex-col items-center justify-center gap-1 rounded-lg px-2 text-[11px] text-[#94A3B8]"
        >
          <Menu className="h-5 w-5" />
          <span>More</span>
        </button>
      </nav>

      {/* Mobile Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <button
            type="button"
            aria-label="Close navigation menu"
            className="flex-1 bg-black/60"
            onClick={() => setDrawerOpen(false)}
          />
          <div className="flex w-72 flex-col border-l border-[#303949] bg-[#202633]">
            <div className="flex h-14 items-center justify-between border-b border-[#303949] px-4">
              <span className="text-sm font-semibold">All Modules</span>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="flex h-9 w-9 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#272E3E] hover:text-[#F1F5F9]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 space-y-1 overflow-y-auto p-3">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeNav === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => {
                      onSelectNav(item.key);
                      setDrawerOpen(false);
                    }}
                    className={`flex min-h-[44px] w-full items-center gap-3 rounded-lg px-3 text-left text-sm ${
                      active
                        ? 'bg-[#F59E0B]/15 font-medium text-[#F59E0B]'
                        : 'text-[#94A3B8] hover:bg-[#272E3E] hover:text-[#F1F5F9]'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
