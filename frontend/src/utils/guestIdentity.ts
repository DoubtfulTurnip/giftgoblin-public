// Who a guest is on this browser: a hidden id (their personal link carries it), a name they chose,
// and whether they have already been shown how to come back. All kept in localStorage.

const SESSION_KEY = 'gg_guest_session';
const NAME_KEY = 'gg_guest_name';
const LINK_SEEN_KEY = 'gg_guest_link_seen';

export const NAME_MAX = 100;

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Private browsing can refuse storage. The page still works for this visit.
  }
}

/** The id behind the personal link. A `?session=` in the address wins, so a link restores claims on a new device. */
export function readGuestId(): { id: string; fromLink: boolean } {
  const fromUrl = new URLSearchParams(window.location.search).get('session');
  if (fromUrl) {
    write(SESSION_KEY, fromUrl);
    return { id: fromUrl, fromLink: true };
  }
  let id = read(SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    write(SESSION_KEY, id);
  }
  return { id, fromLink: false };
}

/** null means never asked. An empty string means they chose to stay anonymous. */
export function getGuestName(): string | null {
  return read(NAME_KEY);
}

export function setGuestName(name: string) {
  write(NAME_KEY, name.trim().slice(0, NAME_MAX));
}

export function hasSeenLinkSheet(): boolean {
  return read(LINK_SEEN_KEY) === '1';
}

export function markLinkSheetSeen() {
  write(LINK_SEEN_KEY, '1');
}
