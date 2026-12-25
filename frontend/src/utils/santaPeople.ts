import type { SantaPerson } from '../types/santa';

const KEY = 'gg_santa_people';

function isPerson(value: unknown): value is SantaPerson {
  if (!value || typeof value !== 'object') return false;
  const p = value as Record<string, unknown>;
  return (
    typeof p.eventId === 'number' &&
    typeof p.name === 'string' &&
    typeof p.token === 'string' &&
    typeof p.eventName === 'string'
  );
}

export function getPeople(): SantaPerson[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter(isPerson) : [];
  } catch {
    return [];
  }
}

function save(people: SantaPerson[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(people));
  } catch {
    // Storage may be full or blocked; remembering people is optional.
  }
}

export function rememberPerson(p: SantaPerson): void {
  const all = getPeople();
  // Keep the account marker when the caller (the personal page) does not know it.
  const existing = all.find((x) => x.token === p.token);
  const userId = p.userId ?? existing?.userId;
  const rest = all.filter((x) => x.token !== p.token && !(x.eventId === p.eventId && x.name === p.name));
  save([...rest, userId !== undefined ? { ...p, userId } : p]);
}

export function forgetPerson(token: string): void {
  save(getPeople().filter((x) => x.token !== token));
}
