# My Learning Hub — UI/UX & Screen Specification

> **Document Status:** Draft v1.0 (Aligned to Approved Baseline: `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5)  
> **Theme:** Premium Dark Mode  
> **Targets:** Desktop browsers (≥ 1024 px) & Android mobile browsers / installed PWA (< 1024 px)  
> **Scope:** All 13 approved v1 modules  
> **Last Updated:** 2026-12-23

---

## 1. Visual Design System

### 1.1 Color Palette (WCAG AA Accessible Contrast)
| Token | Hex | Usage |
|---|---|---|
| `--bg-canvas` | `#151922` | Main app background |
| `--bg-surface` | `#202633` | Cards, panels, modals, sidebar |
| `--bg-elevated` | `#272E3E` | Hover states, dropdowns, active inputs |
| `--accent` | `#F59E0B` | Primary CTAs, active nav indicator, progress highlights, Focus Mode timer |
| `--accent-hover` | `#D97706` | Button hover |
| `--border` | `#303949` | Hairline dividers, card borders |
| `--text-primary` | `#F1F5F9` | Headings, primary data |
| `--text-secondary` | `#94A3B8` | Labels, metadata, timestamps |
| `--status-success` | `#10B981` | Completed, Synced |
| `--status-info` | `#3B82F6` | In Progress, Pending Sync |
| `--status-warning` | `#F59E0B` | Paused, Conflict, Missed Reminder |
| `--status-danger` | `#EF4444` | Urgent, Failed Sync, Permanent Delete |

### 1.2 Typography & Spacing
- Font stack: `Inter, system-ui, -apple-system, sans-serif` (zero external paid fonts; system fallback loads cleanly offline).
- Monospace for timestamps (`01:25:30`), Focus Mode clock, and IDs/diffs: `JetBrains Mono, ui-monospace, monospace`.
- Consistent 4 px spacing grid (`p-4`, `p-6`, `gap-4`), rounded corners (`rounded-xl` cards, `rounded-lg` buttons/inputs).
- Minimal, purposeful transitions only (no distracting animations).

### 1.3 Global Shell & Responsive Navigation

- **Desktop (≥ 1024 px):**
  - Left fixed sidebar (240 px, collapsible to 64 px icon rail):
    - **Overview:** Dashboard
    - **Learning:** Resources, Roadmaps, AI Conversations, Accounts
    - **Productivity:** Tasks, Projects, Reminders, Focus Mode
    - **Insights:** Activity Timeline, Weekly Review
    - **System:** Recycle Bin, Backup & Settings
  - Top bar (56 px):
    - Universal Search trigger (`Search everything…` + `Ctrl/Cmd+K` badge)
    - `+ Quick Add` dropdown (Resource, Task, AI Conversation, Account, Project, Reminder)
    - **Sync Status Pill** (`Synced` / `Pending (3)` / `Conflict (1)` / `Offline` / `Sync Failed` / `Waking server…`)
    - User menu (Profile prefs, Export Backup, Sign Out)
- **Mobile / Android (< 1024 px):**
  - Compact top bar: Search icon, Sync Status dot/pill, `+` Quick Add button.
  - Fixed bottom tab bar (5 slots): **Dashboard**, **Resources**, **Tasks**, **Focus**, **More** (opens drawer with Roadmaps, AI Conversations, Accounts, Projects, Reminders, Activity, Weekly Review, Recycle Bin, Backup & Settings).
  - Minimum touch target size: `44 × 44 px`.

### 1.4 Required UI States (Every Screen)
- **Loading state:** Subtle skeleton cards matching final layout (never blank white/black flash).
- **Empty state:** Friendly icon + short explanation + single primary CTA (e.g., *"No resources yet — Add your first YouTube tutorial or course"*).
- **Error state:** Clear non-technical message + `Retry` button (never raw stack traces).
- **Offline banner:** Calm top notice when offline (*"Offline mode — changes are saved safely on this device and will sync when you reconnect"*).
- **Sync / Conflict banner:** Appears whenever `open_conflicts > 0` (*"1 sync conflict needs review"* → opens Conflict Resolver) or when a remote purge hits an unsynced local edit.

---

## 2. Screen-by-Screen Specification (All 13 Modules)

### Screen 0: Sign-In (`/login`)
- Centered dark card with **My Learning Hub** brand mark, short privacy line (*"Private single-user workspace. Data stays in your private database & local device cache."*), and **Sign in with Google** button.
- Error states: Unauthorized Google account (`403` message), network offline warning, Render waking-up hint.

### Module 1: Dashboard (`/`)
- **Greeting Header:** *"Welcome back, `<First Name>`"* + formatted current date in **`Asia/Kolkata`** + quick-add buttons.
- **KPI Summary Strip (compact, uncluttered):** Total Resources, In Progress, Completed, Paused, Pending Tasks, Active Projects, Upcoming Reminders.
- **Continue Learning (Primary Card):** Top 3–5 active/paused resources showing title, type icon, progress bar, **exact resume point chip (`01:25:30`)**, **Open Link** button (jumps directly to timestamp if YouTube), and **Focus** button.
- **Two-Column Lower Grid (stacks on mobile):**
  - Left: **Pending Tasks** (top 5 by priority/due date with inline check-off) & **Upcoming Reminders** (snooze / complete).
  - Right: **Recent AI Conversations** (platform badge + linked email label + open link) & **Weekly Progress Snapshot** (real counts + link to Weekly Review).
- **Recent Activity Strip:** Latest 5 meaningful timeline events.

### Module 2: Learning Resources Manager (`/resources`)
- Filters: Search, Status (`Not Started` / `In Progress` / `Paused` / `Completed`), Type (`YouTube`, `Course`, `Documentation`, `Website`, `Article`, `PDF`, `Tutorial`, `Other`), Category, Linked Track, Linked Project.
- View toggle: Card Grid / Compact Table.
- Card displays: Title, type badge, creator/platform, category tag, manual progress slider/bar (`0–100%`), **Resume Point** (`01:25:30`), last studied date, Next Action, quick actions (`Open`, `Update Progress`, `Focus`, `Pause/Resume`, `Complete` or **`Reopen`** when completed).
- Create/Edit Drawer: All fields + multi-select linking to **Tracks**, **Projects**, and **Accounts** (optional — independent records fully allowed!).

### Module 3: AI Conversation Organizer (`/conversations`)
- Platform filter pills: `All`, `ChatGPT`, `Gemini`, `Claude`, `Other`.
- Additional filters: Linked Account, Status, Track, Project.
- Card/Row shows: Title, platform badge, **associated account email chip** (clearly answers *"Which account did I use?"*), last discussed topic, last activity date, next action, **`Open Original Chat`** external link button.
- Note: Explicitly manages metadata & links only (no scraping).

### Module 4: Accounts Manager (`/accounts`)
- **Prominent Safety Banner:** *"Directory only — never store passwords, OTPs, recovery codes, or session cookies here."*
- Filter by Category (`AI`, `Code`, `Hosting`, `College`, `Course`, `Internship`, `Other`) and Purpose Label (`Personal`, `College`, `Projects`, `Work`, `Learning`, `Other`).
- Shows: Service name, registered email, purpose pill, login URL button, count of linked AI conversations & learning resources (clicking opens linked items).
- Duplicate active `(service_name, registered_email)` shows clear inline validation error (`409 duplicate_account`).

### Module 5: Learning Roadmap (`/roadmaps`)
- Left pane (or top selector on mobile): **Unlimited Learning Tracks** list with color dot, manual progress bar, status, `+ New Track`.
- Main pane: **Nested Topic Tree** (unlimited nesting, collapse/expand, reorder, inline manual progress & status badge, notes, next action, `+ Add Subtopic`).
- Linked section tabs inside track: **Resources**, **AI Conversations**, **Projects**, **Tasks** (hybrid many-to-many without duplication).
- Safe Delete confirmation modal:
  - Deleting a **track** explicitly states: *"This will move `<Track>` and its `<N>` roadmap topics together to the Recycle Bin. All linked resources, conversations, projects, and tasks will remain untouched."*
  - Deleting a single **topic** clarifies subtopic handling and preserves undo via Recycle Bin.

### Module 6: Daily Tasks (`/tasks`)
- Filter tabs: `Today & Overdue`, `All Pending`, `In Progress`, `Done`, `Cancelled`.
- Sort by Priority (`Urgent` → `Low`), Due Date, or Recently Updated.
- Inline quick-add bar + checkbox to mark `done` (records `completed_at` & Activity Log entry).
- Linked context chips on each task (zero, one, or many links via `task_links`: Resource, Project, Track, AI Conversation, Roadmap Topic).

### Module 7: Reminders & Notifications (`/reminders`)
- Tabs: `Upcoming`, `Missed`, `Completed`, `History` (`notification_logs`).
- Browser notification permission banner (with realistic hint that live notifications work while online/app open; Android background push arrives in Stage B).
- Form fields: Title, Message, Date & Time (`Asia/Kolkata`), Repeat Rule (`Notify once`, `Retry after 30 minutes`, `Repeat daily until completed`, `Weekly` with weekday chips, `Custom interval`), optional linked Task or Resource.
- Actions: `Snooze (15m / 30m / 1h / Tomorrow)`, `Complete`, `Edit`, `Delete`.

### Module 8: Project Tracker (`/projects`)
- Status filter: `Planning`, `In Progress`, `On Hold`, `Completed`.
- Project cards show: Title, status pill, tech stack chips, GitHub link button, Live URL button (if set), next development task, pending features preview, counts of linked resources/chats/tasks.
- Project Detail View (`/projects/:id`): Full notes, pending features list, and tabbed linked **Resources**, **AI Conversations**, **Tracks**, and **Tasks**.

### Module 9: Activity Timeline (`/activity`)
- Chronological feed grouped by date (`Today`, `Yesterday`, formatted IST dates).
- Filter by entity type (`Resource`, `Task`, `Project`, `Track`, `Conversation`, `Focus Session`).
- Shows meaningful milestones only (with optional study minutes badge) + `+ Log Study Session` quick manual entry.
- Read-only append-only design (no edit/delete buttons on historical log rows).

### Module 10: Weekly Review (`/reviews`)
- Header highlights **Sunday review cadence** with week picker (Monday–Sunday in `Asia/Kolkata`).
- Real data metrics (never fabricated): Resources Completed, Resources Progressed, Tasks Completed vs. Pending, Project Updates, Inactive Resources (with last studied date), Total Study Minutes, Active Days.
- **Suggested Next Actions:** Clickable list generated deterministically from real paused/due/inactive records.
- Reflection inputs: *What went well*, *Blockers*, *Next week's top focus*, `Mark Reviewed` button.
- Gentle reminder banner: *"Tip: Export a JSON backup after your Sunday review."*

### Module 11: Universal Search (`Ctrl/Cmd+K` Modal + `/search`)
- Single input searches all **11 content modules** in parallel (works **both online and offline** against IndexedDB).
- Results grouped by module with highlighted match snippet, status pill, and instant jump/open action.
- Keyboard navigable (`↑`/`↓`, `Enter`, `Esc`).

### Module 12: Focus Mode (`/focus`)
- Distraction-free full-screen layout (sidebar auto-hidden; dark `#151922` canvas).
- Displays: Selected learning resource or task, direct **`Open Resource Link`** button (with timestamp!), current **Objective**, large monospace **Study Timer** (driven by `elapsed_seconds` + `active_segment_started_at` so reloads/offline switches never lose elapsed time), live **Session Notes** textarea.
- Controls: `Pause` / `Resume`, `Complete Session` (optionally prompts to update resource progress/resume point & logs activity), `Exit` (asks to pause or complete).

### Module 13: Backup, Restore & Recycle Bin (`/settings/backup` & `/recycle-bin`)
- **Recycle Bin (`/recycle-bin`):**
  - Lists `deleted_items` with entity type badge, display title, deletion date, **days remaining before 30-day expiry**, and grouped topic count for tracks.
  - Actions: `Restore` (one-click, restores original UUIDs & track topic hierarchy), `Delete Permanently` (confirmation modal explicitly stating cascades/reparenting and that linked resources/chats/projects survive), `Empty Recycle Bin` (typed confirmation).
- **Backup & Restore (`/settings/backup`):**
  - `Download Full JSON Backup` (with disclaimer explaining what's excluded: no sessions/tokens/identity).
  - `Export CSV` dropdown for flat tables.
  - `Restore from JSON Backup`: Step 1 upload & **dry-run validation summary** → Step 2 pick `Merge/Upsert` (default) or `Replace Workspace` (explicit confirmation + prompts downloading current backup first) → Step 3 atomic restore progress & result.
  - Storage notice: *"Clearing browser site data will permanently remove unsynced offline changes."*

### Cross-Cutting Modal: Conflict Resolver
- Opens from top-bar Sync Pill (`Conflict (N)`) or Sync Settings.
- Side-by-side comparison showing **only the changed fields** (`Your Local Version` vs. `Server Version`).
- Three explicit buttons: **Keep My Local Version**, **Use Server Version**, **Merge Manually** (editable combined fields).
- Submits via `POST /api/sync/conflicts/{id}/resolve` with a fresh `K2` idempotency key; displays clear message if already resolved on another device or superseded by a newer edit (`C2`).

### Cross-Cutting Action: Sign Out
- **Online:** Confirms server session revoked + clears IndexedDB.
- **Offline:** Clears local IndexedDB immediately on this device and displays an honest warning that server-side revocation is pending until reconnect or automatic expiry.
