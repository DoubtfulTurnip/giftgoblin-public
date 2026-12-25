import { UNREACHABLE_MESSAGE } from '../services/api';

export function santaErrorMessage(err: unknown, fallback?: string): string {
  const e = err as { response?: { status?: number; data?: { detail?: unknown } } } | null;
  const response = e?.response;
  if (!response) return UNREACHABLE_MESSAGE;
  const detail = response.data?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (response.status === 429) return 'Too many tries. Wait a minute and try again.';
  return fallback || 'Something went wrong. Please try again.';
}
