import { type ReactNode, createContext, useCallback, useContext, useState } from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

type ToastKind = 'success' | 'error' | 'info';

interface ToastItem {
  id: string;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  notify: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue>({
  notify: () => {},
});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify = useCallback((message: string, kind: ToastKind = 'success') => {
    const id = crypto.randomUUID();
    setToasts((prev) => [...prev.slice(-3), { id, kind, message }]);
    window.setTimeout(() => dismiss(id), 3800);
  }, [dismiss]);

  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div className="pointer-events-none fixed right-4 bottom-20 z-[60] flex w-full max-w-sm flex-col gap-2 lg:bottom-4">
        {toasts.map((t) => {
          const Icon =
            t.kind === 'error' ? AlertCircle : t.kind === 'info' ? Info : CheckCircle2;
          const tone =
            t.kind === 'error'
              ? 'border-[#EF4444]/40 bg-[#202633] text-[#FCA5A5]'
              : t.kind === 'info'
                ? 'border-[#3B82F6]/40 bg-[#202633] text-[#93C5FD]'
                : 'border-[#10B981]/40 bg-[#202633] text-[#6EE7B7]';
          return (
            <div
              key={t.id}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs shadow-lg ${tone}`}
            >
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />
              <span className="flex-1 text-[#F1F5F9]">{t.message}</span>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                className="text-[#94A3B8] hover:text-[#F1F5F9]"
                aria-label="Dismiss notification"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
