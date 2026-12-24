import { useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import {
  ChevronDown,
  ChevronRight,
  Edit2,
  Map as MapIcon,
  Plus,
  Trash2,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ui/ConfirmDialog.tsx';
import { EmptyState } from '../components/ui/EmptyState.tsx';
import {
  btnDanger,
  btnPrimary,
  btnSecondary,
  cardClass,
  inputClass,
  labelClass,
  selectClass,
} from '../components/ui/FormFields.tsx';
import { Modal } from '../components/ui/Modal.tsx';
import { ProgressBar } from '../components/ui/ProgressBar.tsx';
import { StatusBadge } from '../components/ui/StatusBadge.tsx';
import { useToast } from '../components/ui/ToastProvider.tsx';
import { type LocalEntityBase, db } from '../database/db.ts';
import {
  createLocalRecord,
  softDeleteLocalRecord,
  updateLocalRecord,
} from '../sync/offlineHelpers.ts';

const TRACK_STATUSES = ['active', 'paused', 'completed', 'archived'];
const TOPIC_STATUSES = ['not_started', 'in_progress', 'paused', 'completed'];

export function RoadmapsPage() {
  const { notify } = useToast();
  const [selectedTrackId, setSelectedTrackId] = useState<string | null>(null);
  const [trackModalOpen, setTrackModalOpen] = useState(false);
  const [editingTrack, setEditingTrack] = useState<LocalEntityBase | null>(null);
  const [deletingTrack, setDeletingTrack] = useState<LocalEntityBase | null>(null);
  const [trackForm, setTrackForm] = useState({
    title: '',
    description: '',
    color_hex: '#F59E0B',
    status: 'active',
    progress_percent: 0,
  });

  const [topicModalOpen, setTopicModalOpen] = useState(false);
  const [editingTopic, setEditingTopic] = useState<LocalEntityBase | null>(null);
  const [deletingTopic, setDeletingTopic] = useState<LocalEntityBase | null>(null);
  const [topicForm, setTopicForm] = useState({
    title: '',
    description: '',
    parent_topic_id: '',
    status: 'not_started',
    progress_percent: 0,
    next_action: '',
    notes: '',
    sort_order: 0,
  });
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const bundle = useLiveQuery(async () => {
    const [tracks, topics, trackRes, trackConv, trackProj] = await Promise.all([
      db.learning_tracks.toArray(),
      db.roadmap_topics.toArray(),
      db.track_resources.toArray(),
      db.track_conversations.toArray(),
      db.track_projects.toArray(),
    ]);
    return {
      tracks: tracks
        .filter((t) => !t.deleted_at)
        .sort((a, b) => Number(a.sort_order ?? 0) - Number(b.sort_order ?? 0)),
      topics: topics.filter((t) => !t.deleted_at),
      trackRes: trackRes.filter((l) => !l.deleted_at),
      trackConv: trackConv.filter((l) => !l.deleted_at),
      trackProj: trackProj.filter((l) => !l.deleted_at),
    };
  }, []);

  const activeTrack = useMemo(() => {
    const tracks = bundle?.tracks ?? [];
    if (!tracks.length) return null;
    return tracks.find((t) => t.id === selectedTrackId) ?? tracks[0];
  }, [bundle, selectedTrackId]);

  const trackTopics = useMemo(() => {
    if (!activeTrack) return [];
    return (bundle?.topics ?? [])
      .filter((t) => t.track_id === activeTrack.id)
      .sort((a, b) => Number(a.sort_order ?? 0) - Number(b.sort_order ?? 0));
  }, [bundle, activeTrack]);

  // Helper to block cycles when reparenting
  const getDescendantIds = (topicId: string): Set<string> => {
    const blocked = new Set<string>([topicId]);
    let changed = true;
    while (changed) {
      changed = false;
      for (const t of trackTopics) {
        if (t.parent_topic_id && blocked.has(String(t.parent_topic_id)) && !blocked.has(t.id)) {
          blocked.add(t.id);
          changed = true;
        }
      }
    }
    return blocked;
  };

  const openNewTrack = () => {
    setEditingTrack(null);
    setTrackForm({ title: '', description: '', color_hex: '#F59E0B', status: 'active', progress_percent: 0 });
    setTrackModalOpen(true);
  };

  const openEditTrack = (t: LocalEntityBase) => {
    setEditingTrack(t);
    setTrackForm({
      title: String(t.title ?? ''),
      description: String(t.description ?? ''),
      color_hex: String(t.color_hex ?? '#F59E0B'),
      status: String(t.status ?? 'active'),
      progress_percent: Number(t.progress_percent ?? 0),
    });
    setTrackModalOpen(true);
  };

  const saveTrack = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!trackForm.title.trim()) return;
    const payload = {
      title: trackForm.title.trim(),
      description: trackForm.description.trim() || null,
      color_hex: trackForm.color_hex,
      status: trackForm.status,
      progress_percent: Number(trackForm.progress_percent) || 0,
    };
    if (editingTrack) {
      await updateLocalRecord('learning_tracks', editingTrack, payload);
      notify('Track updated.');
    } else {
      const id = await createLocalRecord('learning_tracks', {
        ...payload,
        sort_order: (bundle?.tracks.length ?? 0),
      });
      setSelectedTrackId(id);
      notify('Learning track created.');
    }
    setTrackModalOpen(false);
  };

  const openNewTopic = (parentId = '') => {
    setEditingTopic(null);
    setTopicForm({
      title: '',
      description: '',
      parent_topic_id: parentId,
      status: 'not_started',
      progress_percent: 0,
      next_action: '',
      notes: '',
      sort_order: trackTopics.length,
    });
    setTopicModalOpen(true);
  };

  const openEditTopic = (t: LocalEntityBase) => {
    setEditingTopic(t);
    setTopicForm({
      title: String(t.title ?? ''),
      description: String(t.description ?? ''),
      parent_topic_id: String(t.parent_topic_id ?? ''),
      status: String(t.status ?? 'not_started'),
      progress_percent: Number(t.progress_percent ?? 0),
      next_action: String(t.next_action ?? ''),
      notes: String(t.notes ?? ''),
      sort_order: Number(t.sort_order ?? 0),
    });
    setTopicModalOpen(true);
  };

  const saveTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTrack || !topicForm.title.trim()) return;
    const payload = {
      track_id: activeTrack.id,
      parent_topic_id: topicForm.parent_topic_id || null,
      title: topicForm.title.trim(),
      description: topicForm.description.trim() || null,
      status: topicForm.progress_percent === 100 ? 'completed' : topicForm.status,
      progress_percent: Number(topicForm.progress_percent) || 0,
      next_action: topicForm.next_action.trim() || null,
      notes: topicForm.notes.trim() || null,
      sort_order: Number(topicForm.sort_order) || 0,
    };
    if (editingTopic) {
      await updateLocalRecord('roadmap_topics', editingTopic, payload);
      notify('Topic updated.');
    } else {
      await createLocalRecord('roadmap_topics', payload);
      notify('Topic added.');
    }
    setTopicModalOpen(false);
  };

  const renderTopicTree = (parentId: string | null, depth = 0) => {
    const children = trackTopics.filter((t) => (t.parent_topic_id || null) === parentId);
    if (children.length === 0) return null;

    return (
      <div className={depth > 0 ? 'ml-5 space-y-2 border-l border-[#303949] pl-3' : 'space-y-2'}>
        {children.map((topic) => {
          const hasChildren = trackTopics.some((t) => t.parent_topic_id === topic.id);
          const isOpen = expanded[topic.id] !== false;
          return (
            <div key={topic.id} className="space-y-2">
              <div className="flex flex-col gap-2 rounded-lg border border-[#303949] bg-[#151922] p-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex min-w-0 flex-1 items-start gap-2">
                  <button
                    type="button"
                    onClick={() => setExpanded((prev) => ({ ...prev, [topic.id]: !isOpen }))}
                    className={`mt-0.5 text-[#94A3B8] hover:text-[#F1F5F9] ${hasChildren ? '' : 'invisible'}`}
                    aria-label="Toggle subtopics"
                  >
                    {isOpen ? (
                      <ChevronDown className="h-4 w-4" />
                    ) : (
                      <ChevronRight className="h-4 w-4" />
                    )}
                  </button>
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-medium text-[#F1F5F9]">
                        {String(topic.title ?? '')}
                      </span>
                      <StatusBadge value={String(topic.status ?? 'not_started')} />
                    </div>
                    <ProgressBar percent={Number(topic.progress_percent ?? 0)} showLabel />
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    onClick={() => openNewTopic(topic.id)}
                    title="Add subtopic"
                    className="rounded-lg border border-[#303949] bg-[#202633] px-2 py-1 text-[11px] text-[#94A3B8] hover:text-[#F1F5F9]"
                  >
                    + Sub
                  </button>
                  <button
                    type="button"
                    onClick={() => openEditTopic(topic)}
                    className="rounded-lg border border-[#303949] bg-[#202633] p-1.5 text-[#94A3B8] hover:text-[#F1F5F9]"
                    aria-label="Edit topic"
                  >
                    <Edit2 className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeletingTopic(topic)}
                    className="rounded-lg border border-[#EF4444]/30 bg-[#EF4444]/10 p-1.5 text-[#FCA5A5] hover:bg-[#EF4444]/20"
                    aria-label="Delete topic"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
              {hasChildren && isOpen && renderTopicTree(topic.id, depth + 1)}
            </div>
          );
        })}
      </div>
    );
  };

  const blockedParentIds = editingTopic ? getDescendantIds(editingTopic.id) : new Set<string>();

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold">Learning Roadmaps</h1>
          <p className="text-xs text-[#94A3B8]">
            Unlimited tracks with nested topics. Same-track reparenting prevents broken trees.
          </p>
        </div>
        <button type="button" onClick={openNewTrack} className={btnPrimary}>
          <Plus className="h-3.5 w-3.5" /> New Track
        </button>
      </div>

      {(bundle?.tracks.length ?? 0) === 0 ? (
        <EmptyState
          icon={MapIcon}
          title="No learning tracks yet"
          description="Create unlimited tracks like Python Backend, React, DSA, or System Design and build nested topic roadmaps."
          actionLabel="Create first track"
          onAction={openNewTrack}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          {/* Track Selector */}
          <div className="space-y-2">
            {(bundle?.tracks ?? []).map((t) => {
              const selected = activeTrack?.id === t.id;
              const resCount = bundle?.trackRes.filter((l) => l.track_id === t.id).length ?? 0;
              const convCount = bundle?.trackConv.filter((l) => l.track_id === t.id).length ?? 0;
              const projCount = bundle?.trackProj.filter((l) => l.track_id === t.id).length ?? 0;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedTrackId(t.id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-colors ${
                    selected
                      ? 'border-[#F59E0B] bg-[#272E3E]'
                      : 'border-[#303949] bg-[#202633] hover:bg-[#272E3E]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2 truncate text-sm font-semibold">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: String(t.color_hex ?? '#F59E0B') }}
                      />
                      {String(t.title ?? '')}
                    </span>
                    <StatusBadge value={String(t.status ?? 'active')} />
                  </div>
                  <ProgressBar
                    percent={Number(t.progress_percent ?? 0)}
                    showLabel
                    className="mt-2"
                  />
                  <p className="mt-1.5 text-[11px] text-[#94A3B8]">
                    {resCount} res · {convCount} chats · {projCount} proj
                  </p>
                </button>
              );
            })}
          </div>

          {/* Selected Track Topics */}
          {activeTrack && (
            <div className={`${cardClass} space-y-4 lg:col-span-2`}>
              <div className="flex flex-col justify-between gap-3 border-b border-[#303949] pb-3 sm:flex-row sm:items-start">
                <div>
                  <h2 className="text-base font-semibold">{String(activeTrack.title ?? '')}</h2>
                  {Boolean(activeTrack.description) && (
                    <p className="mt-0.5 text-xs text-[#94A3B8]">
                      {String(activeTrack.description)}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" onClick={() => openNewTopic('')} className={btnPrimary}>
                    <Plus className="h-3.5 w-3.5" /> Add Topic
                  </button>
                  <button
                    type="button"
                    onClick={() => openEditTrack(activeTrack)}
                    className={btnSecondary}
                  >
                    <Edit2 className="h-3 w-3" /> Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeletingTrack(activeTrack)}
                    className={btnDanger}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>

              {trackTopics.length === 0 ? (
                <p className="rounded-lg border border-dashed border-[#303949] py-8 text-center text-xs text-[#94A3B8]">
                  No topics in this track yet. Click &ldquo;Add Topic&rdquo; to start structuring your roadmap.
                </p>
              ) : (
                renderTopicTree(null)
              )}
            </div>
          )}
        </div>
      )}

      {/* Track Modal */}
      <Modal
        open={trackModalOpen}
        onClose={() => setTrackModalOpen(false)}
        title={editingTrack ? 'Edit Learning Track' : 'Create Learning Track'}
      >
        <form onSubmit={(e) => void saveTrack(e)} className="space-y-3">
          <div>
            <label className={labelClass}>Track Title *</label>
            <input
              type="text"
              value={trackForm.title}
              onChange={(e) => setTrackForm({ ...trackForm, title: e.target.value })}
              placeholder="e.g. FastAPI & Backend Engineering"
              className={inputClass}
              required
            />
          </div>
          <div>
            <label className={labelClass}>Description</label>
            <textarea
              rows={2}
              value={trackForm.description}
              onChange={(e) => setTrackForm({ ...trackForm, description: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className={labelClass}>Status</label>
              <select
                value={trackForm.status}
                onChange={(e) => setTrackForm({ ...trackForm, status: e.target.value })}
                className={selectClass}
              >
                {TRACK_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s.charAt(0).toUpperCase() + s.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Color</label>
              <input
                type="color"
                value={trackForm.color_hex}
                onChange={(e) => setTrackForm({ ...trackForm, color_hex: e.target.value })}
                className="h-9 w-full cursor-pointer rounded-lg border border-[#303949] bg-[#151922] p-1"
              />
            </div>
            <div>
              <label className={labelClass}>Progress: {trackForm.progress_percent}%</label>
              <input
                type="range"
                min={0}
                max={100}
                value={trackForm.progress_percent}
                onChange={(e) =>
                  setTrackForm({ ...trackForm, progress_percent: Number(e.target.value) })
                }
                className="mt-2 w-full accent-[#F59E0B]"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setTrackModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" className={btnPrimary}>
              {editingTrack ? 'Save Track' : 'Create Track'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Topic Modal */}
      <Modal
        open={topicModalOpen}
        onClose={() => setTopicModalOpen(false)}
        title={editingTopic ? 'Edit Topic' : 'Add Roadmap Topic'}
      >
        <form onSubmit={(e) => void saveTopic(e)} className="space-y-3">
          <div>
            <label className={labelClass}>Topic Title *</label>
            <input
              type="text"
              value={topicForm.title}
              onChange={(e) => setTopicForm({ ...topicForm, title: e.target.value })}
              className={inputClass}
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Parent Topic (same track)</label>
              <select
                value={topicForm.parent_topic_id}
                onChange={(e) => setTopicForm({ ...topicForm, parent_topic_id: e.target.value })}
                className={selectClass}
              >
                <option value="">None (Root Topic)</option>
                {trackTopics
                  .filter((t) => !blockedParentIds.has(t.id))
                  .map((t) => (
                    <option key={t.id} value={t.id}>
                      {String(t.title ?? '')}
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Status</label>
              <select
                value={topicForm.status}
                onChange={(e) => setTopicForm({ ...topicForm, status: e.target.value })}
                className={selectClass}
              >
                {TOPIC_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelClass}>Progress: {topicForm.progress_percent}%</label>
              <input
                type="range"
                min={0}
                max={100}
                value={topicForm.progress_percent}
                onChange={(e) =>
                  setTopicForm({ ...topicForm, progress_percent: Number(e.target.value) })
                }
                className="mt-2 w-full accent-[#F59E0B]"
              />
            </div>
            <div>
              <label className={labelClass}>Sort Order</label>
              <input
                type="number"
                value={topicForm.sort_order}
                onChange={(e) =>
                  setTopicForm({ ...topicForm, sort_order: Number(e.target.value) || 0 })
                }
                className={inputClass}
              />
            </div>
          </div>
          <div>
            <label className={labelClass}>Next Action</label>
            <input
              type="text"
              value={topicForm.next_action}
              onChange={(e) => setTopicForm({ ...topicForm, next_action: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Notes</label>
            <textarea
              rows={2}
              value={topicForm.notes}
              onChange={(e) => setTopicForm({ ...topicForm, notes: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setTopicModalOpen(false)} className={btnSecondary}>
              Cancel
            </button>
            <button type="submit" className={btnPrimary}>
              {editingTopic ? 'Save Topic' : 'Add Topic'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={deletingTrack != null}
        onClose={() => setDeletingTrack(null)}
        title="Delete track and nested topics?"
        description={`Moving "${String(deletingTrack?.title ?? '')}" to the Recycle Bin will also group its nested topics. Linked resources, AI chats, projects, and tasks remain untouched.`}
        confirmLabel="Move Track to Bin"
        danger
        onConfirm={async () => {
          if (deletingTrack) {
            await softDeleteLocalRecord('learning_tracks', deletingTrack);
            notify('Track moved to Recycle Bin.');
          }
        }}
      />

      <ConfirmDialog
        open={deletingTopic != null}
        onClose={() => setDeletingTopic(null)}
        title="Move topic to Recycle Bin?"
        description={`"${String(deletingTopic?.title ?? '')}" will move to the Recycle Bin. Any linked records remain safe.`}
        confirmLabel="Move to Bin"
        danger
        onConfirm={async () => {
          if (deletingTopic) {
            await softDeleteLocalRecord('roadmap_topics', deletingTopic);
            notify('Topic moved to Recycle Bin.');
          }
        }}
      />
    </div>
  );
}
