import { humanizeLabel } from '../../utils/format.ts';

const TONE_MAP: Record<string, string> = {
  // Statuses
  completed: 'bg-[#10B981]/15 text-[#6EE7B7] border-[#10B981]/30',
  done: 'bg-[#10B981]/15 text-[#6EE7B7] border-[#10B981]/30',
  reviewed: 'bg-[#10B981]/15 text-[#6EE7B7] border-[#10B981]/30',
  synced: 'bg-[#10B981]/15 text-[#6EE7B7] border-[#10B981]/30',
  in_progress: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  active: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  running: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  scheduled: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  pending: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  paused: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  on_hold: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  snoozed: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  conflict: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  urgent: 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/30',
  high: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
  missed: 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/30',
  failed: 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/30',
  cancelled: 'bg-[#94A3B8]/15 text-[#94A3B8] border-[#94A3B8]/30',
  archived: 'bg-[#94A3B8]/15 text-[#94A3B8] border-[#94A3B8]/30',
  not_started: 'bg-[#94A3B8]/15 text-[#CBD5E1] border-[#94A3B8]/30',
  todo: 'bg-[#94A3B8]/15 text-[#CBD5E1] border-[#94A3B8]/30',
  planning: 'bg-[#94A3B8]/15 text-[#CBD5E1] border-[#94A3B8]/30',
  low: 'bg-[#94A3B8]/15 text-[#94A3B8] border-[#94A3B8]/30',
  medium: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  // AI Platforms
  chatgpt: 'bg-[#10B981]/15 text-[#6EE7B7] border-[#10B981]/30',
  gemini: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/30',
  claude: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/30',
};

interface StatusBadgeProps {
  value: string | null | undefined;
  label?: string;
}

export function StatusBadge({ value, label }: StatusBadgeProps) {
  const key = (value ?? '').toLowerCase();
  const classes = TONE_MAP[key] ?? 'bg-[#272E3E] text-[#CBD5E1] border-[#303949]';
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium ${classes}`}
    >
      {label ?? humanizeLabel(value)}
    </span>
  );
}
