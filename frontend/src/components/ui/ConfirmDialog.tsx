import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { Modal } from './Modal.tsx';

interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void | Promise<void>;
  title: string;
  description: string;
  confirmLabel?: string;
  danger?: boolean;
  requireText?: string;
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm',
  danger = false,
  requireText,
}: ConfirmDialogProps) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);

  const canConfirm = !requireText || typed.trim() === requireText;

  const handleConfirm = async () => {
    if (!canConfirm || busy) return;
    setBusy(true);
    try {
      await onConfirm();
      setTyped('');
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title={title} maxWidthClass="max-w-md">
      <div className="space-y-4">
        <div className="flex gap-3">
          {danger && (
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EF4444]/15 text-[#EF4444]">
              <AlertTriangle className="h-5 w-5" />
            </div>
          )}
          <p className="text-sm leading-relaxed text-[#94A3B8]">{description}</p>
        </div>

        {requireText && (
          <div>
            <label className="mb-1.5 block text-xs text-[#94A3B8]">
              Type <code className="rounded bg-[#151922] px-1.5 py-0.5 font-mono text-[#F59E0B]">{requireText}</code> to confirm
            </label>
            <input
              type="text"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              className="w-full rounded-lg border border-[#303949] bg-[#151922] px-3 py-2 text-sm text-[#F1F5F9] focus:border-[#F59E0B] focus:outline-none"
            />
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={() => {
              setTyped('');
              onClose();
            }}
            className="rounded-lg border border-[#303949] bg-[#151922] px-3.5 py-2 text-xs font-medium text-[#F1F5F9] hover:bg-[#272E3E]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canConfirm || busy}
            onClick={() => void handleConfirm()}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
              danger
                ? 'bg-[#EF4444] text-white hover:bg-[#DC2626]'
                : 'bg-[#F59E0B] text-[#151922] hover:bg-[#D97706]'
            }`}
          >
            {busy ? 'Working…' : confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  );
}
