import { useLiveQuery } from 'dexie-react-hooks';
import {
  Activity,
  ArrowRight,
  Bell,
  BookOpen,
  Bot,
  CalendarCheck,
  CheckSquare,
  ExternalLink,
  FolderKanban,
  Play,
  Plus,
  Timer,
} from 'lucide-react';
import type { NavKey } from '../App.tsx';
import { cardClass } from '../components/ui/FormFields.tsx';
import { ProgressBar } from '../components/ui/ProgressBar.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import {
  buildResumeUrl,
  formatDateTimeIST,
  formatDurationLabel,
  isOverdue,
  sanitizeExternalUrl,
} from '../utils/format.ts';

interface DashboardPageProps {
  onNavigate: (key: NavKey) => void;
  onStartFocus: (target: { resourceId?: string; taskId?: string; title?: string }) => void;
}

export function DashboardPage({ onNavigate, onStartFocus }: DashboardPageProps) {
  const data = useLiveQuery(async () => {
    const [resources, conversations, tasks, projects, reminders, activity, accounts] =
      await Promise.all([
        db.learning_resources.toArray(),
        db.ai_conversations.toArray(),
        db.tasks.toArray(),
        db.projects.toArray(),
        db.reminders.toArray(),
        db.activity_logs.toArray(),
        db.accounts.toArray(),
      ]);

    const activeRes = resources.filter((r) => !r.deleted_at);
    const activeConv = conversations.filter((c) => !c.deleted_at);
    const activeTasks = tasks.filter((t) => !t.deleted_at);
    const activeProj = projects.filter((p) => !p.deleted_at);
    const activeRem = reminders.filter((r) => !r.deleted_at);
    const activeAcc = accounts.filter((a) => !a.deleted_at);
    const accountMap = new Map(activeAcc.map((a) => [a.id, a]));

    const now = new Date();
    const weekStart = new Date(now);
    const day = (now.getDay() + 6) % 7;
    weekStart.setDate(now.getDate() - day);
    weekStart.setHours(0, 0, 0, 0);

    const weekActivity = activity.filter((a) => {
      const t = a.occurred_at ? new Date(String(a.occurred_at)).getTime() : 0;
      return t >= weekStart.getTime();
    });

    const continueLearning = [...activeRes]
      .filter((r) => r.status === 'in_progress' || r.status === 'paused')
      .sort((a, b) =>
        String(b.last_studied_at ?? b.updated_at ?? '').localeCompare(
          String(a.last_studied_at ?? a.updated_at ?? ''),
        ),
      )
      .slice(0, 5);

    const recentConversations = [...activeConv]
      .sort((a, b) =>
        String(b.last_activity_at ?? b.updated_at ?? '').localeCompare(
          String(a.last_activity_at ?? a.updated_at ?? ''),
        ),
      )
      .slice(0, 5)
      .map((c): LocalEntityBase & { accountEmail: string } => ({
        ...c,
        accountEmail: c.account_id
          ? String(accountMap.get(String(c.account_id))?.registered_email ?? '')
          : '',
      }));

    const pendingTasks = [...activeTasks]
      .filter((t) => t.status === 'todo' || t.status === 'in_progress')
      .sort((a, b) => String(a.due_at ?? '9999').localeCompare(String(b.due_at ?? '9999')))
      .slice(0, 5);

    const upcomingReminders = [...activeRem]
      .filter((r) => r.status === 'scheduled' || r.status === 'snoozed' || r.status === 'missed')
      .sort((a, b) => String(a.remind_at ?? '').localeCompare(String(b.remind_at ?? '')))
      .slice(0, 5);

    const recentActivity = [...activity]
      .sort((a, b) => String(b.occurred_at ?? '').localeCompare(String(a.occurred_at ?? '')))
      .slice(0, 6);

    return {
      counts: {
        totalResources: activeRes.length,
        inProgress: activeRes.filter((r) => r.status === 'in_progress').length,
        completed: activeRes.filter((r) => r.status === 'completed').length,
        pendingTasks: activeTasks.filter((t) => t.status === 'todo' || t.status === 'in_progress')
          .length,
        activeProjects: activeProj.filter((p) => p.status === 'in_progress').length,
        upcomingReminders: upcomingReminders.length,
      },
      weekly: {
        studyMinutes: weekActivity.reduce((s, a) => s + (Number(a.study_minutes) || 0), 0),
        resourcesCompleted: activeRes.filter((r) => {
          const t = r.completed_at ? new Date(String(r.completed_at)).getTime() : 0;
          return r.status === 'completed' && t >= weekStart.getTime();
        }).length,
        tasksCompleted: activeTasks.filter((t) => {
          const ts = t.completed_at ? new Date(String(t.completed_at)).getTime() : 0;
          return t.status === 'done' && ts >= weekStart.getTime();
        }).length,
        actionsLogged: weekActivity.length,
      },
      continueLearning,
      recentConversations,
      pendingTasks,
      upcomingReminders,
      recentActivity,
    };
  }, []);

  const formattedDate = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  const stats = [
    { label: 'Total Resources', value: data?.counts.totalResources ?? 0, icon: BookOpen, nav: 'resources' as NavKey },
    { label: 'In Progress', value: data?.counts.inProgress ?? 0, icon: Play, nav: 'resources' as NavKey },
    { label: 'Completed', value: data?.counts.completed ?? 0, icon: CalendarCheck, nav: 'resources' as NavKey },
    { label: 'Pending Tasks', value: data?.counts.pendingTasks ?? 0, icon: CheckSquare, nav: 'tasks' as NavKey },
    { label: 'Active Projects', value: data?.counts.activeProjects ?? 0, icon: FolderKanban, nav: 'projects' as NavKey },
    { label: 'Reminders', value: data?.counts.upcomingReminders ?? 0, icon: Bell, nav: 'reminders' as NavKey },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">My Learning Hub</h1>
          <p className="text-sm text-[#94A3B8]">{formattedDate} (IST)</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('resources')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#F59E0B] px-3 py-2 text-xs font-semibold text-[#151922] hover:bg-[#D97706]"
          >
            <Plus className="h-3.5 w-3.5" /> Add Resource
          </button>
          <button
            type="button"
            onClick={() => onNavigate('focus')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#303949] bg-[#202633] px-3 py-2 text-xs font-medium text-[#F1F5F9] hover:bg-[#272E3E]"
          >
            <Timer className="h-3.5 w-3.5 text-[#F59E0B]" /> Focus Mode
          </button>
        </div>
      </div>

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <button
              key={s.label}
              type="button"
              onClick={() => onNavigate(s.nav)}
              className="rounded-xl border border-[#303949] bg-[#202633] p-4 text-left transition-colors hover:border-[#F59E0B]/50 hover:bg-[#272E3E]"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-[#94A3B8]">{s.label}</span>
                <Icon className="h-3.5 w-3.5 text-[#94A3B8]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-semibold text-[#F1F5F9]">{s.value}</p>
            </button>
          );
        })}
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        <div className={`${cardClass} lg:col-span-2`}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Continue Learning</h2>
            <button type="button" onClick={() => onNavigate('resources')} className="inline-flex items-center gap-1 text-xs text-[#F59E0B] hover:underline">
              View all <ArrowRight className="h-3 w-3" />
            </button>
          </div>
          {!data || data.continueLearning.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#303949] px-4 py-6 text-center text-xs text-[#94A3B8]">
              No active or paused resources yet. Add a course, YouTube tutorial, or doc to track where you stopped.
            </p>
          ) : (
            <div className="space-y-2.5">
              {data.continueLearning.map((r) => {
                const resumeUrl = buildResumeUrl(
                  r.url as string | null,
                  r.resume_point as string | null,
                  r.resume_seconds as number | null,
                );
                return (
                  <div
                    key={r.id}
                    className="flex flex-col gap-2 rounded-lg border border-[#303949] bg-[#151922] p-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-medium text-[#F1F5F9]">{String(r.title ?? '')}</span>
                        <StatusBadge value={String(r.status ?? '')} />
                        {Boolean(r.resume_point) && (
                          <code className="rounded bg-[#202633] px-1.5 py-0.5 font-mono text-[11px] text-[#F59E0B]">
                            {String(r.resume_point)}
                          </code>
                        )}
                      </div>
                      <ProgressBar percent={Number(r.progress_percent ?? 0)} showLabel />
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {resumeUrl && (
                        <a href={resumeUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 rounded-lg border border-[#303949] bg-[#202633] px-2.5 py-1.5 text-xs text-[#F1F5F9] hover:bg-[#272E3E]">
                          Resume <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => onStartFocus({ resourceId: r.id, title: String(r.title ?? '') })}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#F59E0B]/15 px-2.5 py-1.5 text-xs font-medium text-[#F59E0B] hover:bg-[#F59E0B]/25"
                      >
                        <Timer className="h-3 w-3" /> Focus
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className={cardClass}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">This Week</h2>
            <button type="button" onClick={() => onNavigate('reviews')} className="inline-flex items-center gap-1 text-xs text-[#F59E0B] hover:underline">
              Weekly Review <ArrowRight className="h-3 w-3" />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
              <p className="text-[11px] text-[#94A3B8]">Study Time</p>
              <p className="mt-1 font-mono text-lg font-semibold text-[#F59E0B]">{formatDurationLabel(data?.weekly.studyMinutes ?? 0)}</p>
            </div>
            <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
              <p className="text-[11px] text-[#94A3B8]">Tasks Done</p>
              <p className="mt-1 font-mono text-lg font-semibold text-[#10B981]">{data?.weekly.tasksCompleted ?? 0}</p>
            </div>
            <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
              <p className="text-[11px] text-[#94A3B8]">Completed</p>
              <p className="mt-1 font-mono text-lg font-semibold text-[#F1F5F9]">{data?.weekly.resourcesCompleted ?? 0}</p>
            </div>
            <div className="rounded-lg border border-[#303949] bg-[#151922] p-3">
              <p className="text-[11px] text-[#94A3B8]">Logs</p>
              <p className="mt-1 font-mono text-lg font-semibold text-[#3B82F6]">{data?.weekly.actionsLogged ?? 0}</p>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-[#94A3B8]">Weekly reviews run every Sunday from real stored data.</p>
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        <div className={cardClass}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold"><CheckSquare className="h-4 w-4 text-[#F59E0B]" /> Pending Tasks</h2>
            <button type="button" onClick={() => onNavigate('tasks')} className="text-xs text-[#F59E0B] hover:underline">Manage</button>
          </div>
          {!data || data.pendingTasks.length === 0 ? (
            <p className="py-4 text-center text-xs text-[#94A3B8]">All caught up!</p>
          ) : (
            <ul className="space-y-2">
              {data.pendingTasks.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2 rounded-lg border border-[#303949] bg-[#151922] px-3 py-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-[#F1F5F9]">{String(t.title ?? '')}</p>
                    <p className={`text-[11px] ${isOverdue(t.due_at as string | null, String(t.status ?? '')) ? 'text-[#FCA5A5]' : 'text-[#94A3B8]'}`}>
                      {t.due_at ? formatDateTimeIST(String(t.due_at)) : 'No due date'}
                    </p>
                  </div>
                  <StatusBadge value={String(t.priority ?? 'medium')} />
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className={cardClass}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold"><Bot className="h-4 w-4 text-[#3B82F6]" /> Recent AI Chats</h2>
            <button type="button" onClick={() => onNavigate('conversations')} className="text-xs text-[#F59E0B] hover:underline">View all</button>
          </div>
          {!data || data.recentConversations.length === 0 ? (
            <p className="py-4 text-center text-xs text-[#94A3B8]">Save ChatGPT, Gemini, or Claude links with the exact account used.</p>
          ) : (
            <ul className="space-y-2">
              {data.recentConversations.map((c) => {
                const safeUrl = sanitizeExternalUrl(c.url as string | null);
                return (
                  <li key={c.id} className="flex items-center justify-between gap-2 rounded-lg border border-[#303949] bg-[#151922] px-3 py-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-[#F1F5F9]">{String(c.title ?? '')}</p>
                      <p className="truncate text-[11px] text-[#94A3B8]">{c.accountEmail || 'No account linked'}</p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <StatusBadge value={String(c.platform ?? 'other')} />
                      {safeUrl && (
                        <a href={safeUrl} target="_blank" rel="noopener noreferrer" className="text-[#94A3B8] hover:text-[#F59E0B]" aria-label="Open conversation">
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className={cardClass}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold"><Bell className="h-4 w-4 text-[#F59E0B]" /> Upcoming Reminders</h2>
            <button type="button" onClick={() => onNavigate('reminders')} className="text-xs text-[#F59E0B] hover:underline">View all</button>
          </div>
          {!data || data.upcomingReminders.length === 0 ? (
            <p className="py-4 text-center text-xs text-[#94A3B8]">No pending reminders.</p>
          ) : (
            <ul className="space-y-2">
              {data.upcomingReminders.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-2 rounded-lg border border-[#303949] bg-[#151922] px-3 py-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-[#F1F5F9]">{String(r.title ?? '')}</p>
                    <p className="text-[11px] text-[#94A3B8]">{formatDateTimeIST(String(r.remind_at ?? ''))}</p>
                  </div>
                  <StatusBadge value={String(r.status ?? 'scheduled')} />
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className={cardClass}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold"><Activity className="h-4 w-4 text-[#10B981]" /> Recent Activity</h2>
          <button type="button" onClick={() => onNavigate('activity')} className="text-xs text-[#F59E0B] hover:underline">Full timeline</button>
        </div>
        {!data || data.recentActivity.length === 0 ? (
          <p className="py-4 text-center text-xs text-[#94A3B8]">Activity events appear here as you study, complete tasks, and finish focus sessions.</p>
        ) : (
          <ul className="divide-y divide-[#303949]">
            {data.recentActivity.map((a) => (
              <li key={a.id} className="flex items-center justify-between gap-3 py-2 text-xs">
                <span className="text-[#F1F5F9]">{String(a.summary ?? '')}</span>
                <span className="shrink-0 text-[11px] text-[#94A3B8]">{formatDateTimeIST(String(a.occurred_at ?? ''))}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
