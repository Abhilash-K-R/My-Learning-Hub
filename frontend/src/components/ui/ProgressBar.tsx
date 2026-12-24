interface ProgressBarProps {
  percent: number;
  className?: string;
  showLabel?: boolean;
}

export function ProgressBar({ percent, className = '', showLabel = false }: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(percent || 0)));
  const color = clamped === 100 ? 'bg-[#10B981]' : 'bg-[#F59E0B]';
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#151922]">
        <div
          className={`h-full rounded-full transition-all duration-200 ${color}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
      {showLabel && (
        <span className="w-9 text-right font-mono text-[11px] text-[#94A3B8]">{clamped}%</span>
      )}
    </div>
  );
}
