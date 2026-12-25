export const RESERVATION_DAYS = 7;

export function formatExpiry(iso?: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
}

export function reservedMessage(expiresAt?: string | null): string {
  const until = formatExpiry(expiresAt);
  return until
    ? `Reserved. Buy it by ${until} or it goes back to being available to others.`
    : `Reserved for ${RESERVATION_DAYS} days. If you haven't bought it by then, it goes back to being available to others.`;
}
