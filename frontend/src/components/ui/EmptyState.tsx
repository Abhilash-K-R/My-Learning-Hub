import type { LucideIcon } from 'lucide-react';

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ icon: Icon, title, description, actionLabel, onAction }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#303949] bg-[#202633]/60 px-6 py-12 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#272E3E] text-[#94A3B8]">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-[#F1F5F9]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-[#94A3B8]">{description}</p>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-4 rounded-lg bg-[#F59E0B] px-3.5 py-2 text-xs font-semibold text-[#151922] transition-colors hover:bg-[#D97706]"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}
