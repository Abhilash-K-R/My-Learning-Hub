import { AlertCircle, Lock, RefreshCw } from 'lucide-react';
import { startGoogleSignIn } from '../services/auth.ts';

interface LoginPageProps {
  errorMessage?: string | null;
  sessionExpired?: boolean;
  onRetry?: () => void;
}

export function LoginPage({ errorMessage, sessionExpired, onRetry }: LoginPageProps) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#151922] p-4 text-[#F1F5F9]">
      <div className="w-full max-w-md rounded-2xl border border-[#303949] bg-[#202633] p-8 shadow-2xl">
        <div className="flex flex-col items-center text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#F59E0B] bg-[#151922] text-xl font-bold text-[#F59E0B]">
            M
          </div>
          <h1 className="mt-4 text-2xl font-semibold tracking-tight">My Learning Hub</h1>
          <p className="mt-2 text-sm text-[#94A3B8]">
            Private single-user command centre. Only your authorized Google account can sign in.
          </p>
        </div>

        {sessionExpired && (
          <div className="mt-6 flex items-start gap-2.5 rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3 text-sm text-[#F59E0B]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>Your session has expired. Sign in again to continue syncing your workspace.</span>
          </div>
        )}

        {errorMessage && (
          <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 p-3 text-sm text-[#FCA5A5]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <button
          type="button"
          onClick={() => startGoogleSignIn('/')}
          className="mt-6 flex w-full items-center justify-center gap-2 rounded-lg bg-[#F59E0B] px-4 py-2.5 text-sm font-semibold text-[#151922] transition-colors hover:bg-[#D97706]"
        >
          <span>Sign in with Google</span>
        </button>

        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg border border-[#303949] bg-[#151922] px-4 py-2 text-sm text-[#94A3B8] transition-colors hover:bg-[#272E3E] hover:text-[#F1F5F9]"
          >
            <RefreshCw className="h-4 w-4" />
            <span>Retry connection</span>
          </button>
        )}

        <div className="mt-6 flex items-center justify-center gap-1.5 text-xs text-[#94A3B8]">
          <Lock className="h-3.5 w-3.5" />
          <span>No session tokens stored in localStorage · HttpOnly cookie auth</span>
        </div>
      </div>
    </div>
  );
}
