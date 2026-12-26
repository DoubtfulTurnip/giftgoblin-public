import { publicOrigin } from '../utils/serverConnection';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CloudOff, Gift, Lock, ShoppingBag } from 'lucide-react';
import api from '../services/api';
import { confettiPop } from '../utils/confetti';
import { RESERVATION_DAYS } from '../utils/reservations';
import { Button, ConfirmModal } from '../components/ui';
import { formatPrice } from '../utils/currency';
import { santaErrorMessage } from '../utils/santaErrors';
import { useSantaPageMeta } from '../utils/useSantaPageMeta';
import {
  getGuestName,
  hasSeenLinkSheet,
  markLinkSheetSeen,
  readGuestId,
  setGuestName,
} from '../utils/guestIdentity';
import { GuestBar } from '../components/guest/GuestBar';
import { GuestItemCard } from '../components/guest/GuestItemCard';
import { ClaimModal } from '../components/guest/ClaimModal';
import { ContributeModal } from '../components/guest/ContributeModal';
import type { ContributionInput } from '../components/guest/ContributeModal';
import { LinkSheet } from '../components/guest/LinkSheet';
import { MyClaimsDrawer } from '../components/guest/MyClaimsDrawer';
import type { ClaimEntry, GuestContribution, GuestItem, GuestWishlist } from '../components/guest/guestTypes';

type LoadState = 'loading' | 'ready' | 'notfound' | 'error';

const WELCOME = 'Welcome back. Your claims are restored on this device.';

export function GuestWishlistPage() {
  useSantaPageMeta();
  const token = window.location.pathname.split('/share/')[1]?.split('/')[0] ?? '';
  const [guest] = useState(readGuestId);
  const [name, setName] = useState<string | null>(getGuestName);
  const [wishlist, setWishlist] = useState<GuestWishlist | null>(null);
  const [contribs, setContribs] = useState<GuestContribution[]>([]);
  const [contribsFailed, setContribsFailed] = useState(false);
  const [loadState, setLoadState] = useState<LoadState>('loading');
  const [loadMessage, setLoadMessage] = useState('');

  const [claimTarget, setClaimTarget] = useState<{ item: GuestItem; type: 'reserve' | 'purchase' } | null>(null);
  const [claimBusy, setClaimBusy] = useState(false);
  const [claimError, setClaimError] = useState('');
  const [contributeItem, setContributeItem] = useState<GuestItem | null>(null);
  const [contributeBusy, setContributeBusy] = useState(false);
  const [contributeError, setContributeError] = useState('');

  const [linkOpen, setLinkOpen] = useState(false);
  const [claimsOpen, setClaimsOpen] = useState(false);
  const [confirmEntry, setConfirmEntry] = useState<ClaimEntry | null>(null);
  const [undoBusyKey, setUndoBusyKey] = useState<string | null>(null);
  const [drawerError, setDrawerError] = useState('');

  const [status, setStatus] = useState(guest.fromLink ? WELCOME : '');
  const [alertText, setAlertText] = useState('');
  const statusTimer = useRef<number | undefined>(undefined);
  const linkButtonRef = useRef<HTMLButtonElement>(null);
  const claimsButtonRef = useRef<HTMLButtonElement>(null);

  const personalUrl = `${publicOrigin()}/share/${token}?session=${encodeURIComponent(guest.id)}`;

  const announce = useCallback((message: string, ms = 6000) => {
    window.clearTimeout(statusTimer.current);
    setStatus(message);
    statusTimer.current = window.setTimeout(() => setStatus(''), ms);
  }, []);

  useEffect(() => {
    if (guest.fromLink) {
      // Someone arriving by their personal link already knows it, so do not offer it again.
      markLinkSheetSeen();
      statusTimer.current = window.setTimeout(() => setStatus(''), 12000);
    }
    return () => window.clearTimeout(statusTimer.current);
  }, [guest.fromLink]);

  /** Fetch the list and the guest's own claims. Returns false when it could not. */
  const load = useCallback(
    async (initial = false): Promise<boolean> => {
      try {
        const data = (await api.getGuestWishlist(token, guest.id)) as GuestWishlist;
        setWishlist(data);
        setLoadState('ready');
        const hasContribution = data.items.some((i) => (i.my_contribution_amount ?? 0) > 0);
        if (hasContribution) {
          try {
            setContribs(await api.getGuestMyContributions(token, guest.id));
            setContribsFailed(false);
          } catch {
            setContribsFailed(true);
          }
        } else {
          setContribs([]);
          setContribsFailed(false);
        }
        if (initial) {
          const mine = data.items.find((i) => i.my_claim);
          if (mine || hasContribution) markLinkSheetSeen();
          const known = mine?.my_claim?.guest_name;
          if (known && getGuestName() === null) {
            setGuestName(known);
            setName(known);
          }
        }
        return true;
      } catch (err) {
        const code = (err as { response?: { status?: number } })?.response?.status;
        const message = santaErrorMessage(err, 'We could not load this wishlist. Please try again.');
        if (initial) {
          setLoadMessage(message);
          setLoadState(code === 404 ? 'notfound' : 'error');
        } else {
          setAlertText(message);
        }
        return false;
      }
    },
    [token, guest.id],
  );

  useEffect(() => {
    if (!token) {
      setLoadMessage('This link is not valid.');
      setLoadState('notfound');
      return;
    }
    load(true);
  }, [token, load]);

  const entries: ClaimEntry[] = useMemo(() => {
    const out: ClaimEntry[] = [];
    const items = wishlist?.items ?? [];
    items.forEach((item) => {
      if (item.my_claim) {
        out.push({
          key: `claim-${item.id}`,
          kind: item.my_claim.claim_type,
          itemId: item.id,
          title: item.title,
          quantity: item.my_claim.quantity,
        });
      }
    });
    contribs.forEach((c) => {
      const item = items.find((i) => i.id === c.item_id);
      if (!item) return;
      out.push({
        key: `contribution-${c.id}`,
        kind: 'contribution',
        itemId: item.id,
        title: item.title,
        quantity: 1,
        amount: c.amount,
        currency: item.currency || 'USD',
        contributionId: c.id,
      });
    });
    return out;
  }, [wishlist, contribs]);

  const showBar = name !== null || entries.length > 0;

  const afterSuccess = async (chosenName: string, message: string, focusItemId?: number, celebrate = true) => {
    if (name === null || chosenName !== name) {
      setGuestName(chosenName);
      setName(chosenName);
    }
    setClaimTarget(null);
    setContributeItem(null);
    if (celebrate) confettiPop();
    await load();
    announce(message);
    if (!hasSeenLinkSheet()) {
      markLinkSheetSeen();
      setLinkOpen(true);
    } else if (focusItemId !== undefined) {
      window.setTimeout(() => document.getElementById(`undo-${focusItemId}`)?.focus(), 60);
    }
  };

  const submitClaim = async (chosenName: string) => {
    if (!claimTarget) return;
    const { item, type } = claimTarget;
    setClaimBusy(true);
    setClaimError('');
    try {
      await api.guestClaimItem(token, item.id, type, guest.id, chosenName || undefined, 1);
      await afterSuccess(
        chosenName,
        type === 'reserve'
          ? `Reserved ${item.title} for ${RESERVATION_DAYS} days. If it isn't bought by then it becomes available to others again.`
          : `Marked ${item.title} as bought.`,
        item.id,
        type !== 'reserve',
      );
    } catch (err) {
      setClaimError(santaErrorMessage(err, 'We could not save that. Please try again.'));
    } finally {
      setClaimBusy(false);
    }
  };

  const submitContribution = async (input: ContributionInput) => {
    if (!contributeItem) return;
    const item = contributeItem;
    setContributeBusy(true);
    setContributeError('');
    try {
      await api.guestContribute(
        token,
        item.id,
        input.amount,
        input.message || undefined,
        input.anonymous,
        guest.id,
        input.name || undefined,
      );
      await afterSuccess(input.name, `Added your contribution to ${item.title}.`);
    } catch (err) {
      setContributeError(santaErrorMessage(err, 'We could not add your contribution. Please try again.'));
    } finally {
      setContributeBusy(false);
    }
  };

  const runUndo = async (entry: ClaimEntry) => {
    setUndoBusyKey(entry.key);
    setDrawerError('');
    try {
      if (entry.kind === 'contribution' && entry.contributionId !== undefined) {
        await api.guestRemoveContribution(token, entry.contributionId, guest.id);
      } else {
        await api.guestUnclaimItem(token, entry.itemId, guest.id);
      }
      setConfirmEntry(null);
      await load();
      announce(
        entry.kind === 'contribution'
          ? `Removed your contribution to ${entry.title}.`
          : `Removed your claim on ${entry.title}.`,
      );
    } catch (err) {
      setConfirmEntry(null);
      const message = santaErrorMessage(err, 'We could not undo that. Please try again.');
      if (claimsOpen) setDrawerError(message);
      else setAlertText(message);
    } finally {
      setUndoBusyKey(null);
    }
  };

  // Reservations are easy to redo, so they undo at once. Purchases and money ask first.
  const requestUndo = (entry: ClaimEntry) => {
    if (entry.kind === 'reserve') void runUndo(entry);
    else setConfirmEntry(entry);
  };

  const undoItem = (item: GuestItem) => {
    const entry = entries.find((e) => e.key === `claim-${item.id}`);
    if (entry) requestUndo(entry);
  };

  const saveName = (next: string) => {
    setGuestName(next);
    setName(next);
    announce(
      next
        ? `Your name is now ${next}. Claims you made before keep the name you used then.`
        : 'You will show as Anonymous from now on. Claims you made before keep their name.',
    );
  };

  const confirmedLink = async () => {
    try {
      await api.confirmGuestManagementLink(token, guest.id);
    } catch {
      // Best effort: the link is theirs either way.
    }
    announce('Thanks. Keep your link safe.');
  };

  if (loadState === 'loading') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface text-text-primary">
        <div role="status" className="text-center">
          <Gift className="mx-auto mb-4 h-10 w-10 text-goblin-700 dark:text-goblin-400" aria-hidden="true" />
          <p className="text-text-secondary">Loading wishlist...</p>
        </div>
      </div>
    );
  }

  if (loadState !== 'ready' || !wishlist) {
    const gone = loadState === 'notfound';
    const StateIcon = gone ? Lock : CloudOff;
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface text-text-primary">
        <div className="max-w-md px-6 text-center">
          <StateIcon className="mx-auto mb-4 h-12 w-12 text-text-secondary" aria-hidden="true" />
          <h1 className="mb-2 font-display text-2xl text-text-primary">
            {gone ? 'This link is not available' : 'We could not load this wishlist'}
          </h1>
          <p className="text-text-secondary">{loadMessage}</p>
          {!gone && (
            <Button type="button" className="mt-4 min-h-[44px] !bg-goblin-700 hover:!bg-goblin-600" onClick={() => window.location.reload()}>
              Try again
            </Button>
          )}
        </div>
      </div>
    );
  }

  const shownName = name ?? '';

  return (
    <div className="min-h-screen bg-surface-raised text-text-primary">
      <header className="mx-auto max-w-5xl px-4 pb-5 pt-8 text-center">
        <Gift className="mx-auto mb-2 h-9 w-9 text-goblin-700 dark:text-goblin-400" aria-hidden="true" />
        <h1 className="font-display text-3xl text-text-primary">{wishlist.name}</h1>
        {wishlist.description && <p className="mt-2 text-text-secondary">{wishlist.description}</p>}
        <p className="mt-1 text-sm text-text-secondary">
          {wishlist.owner}'s wishlist
          {wishlist.share_label && ` · ${wishlist.share_label}`}
        </p>
        <p className="mt-2 text-sm text-text-secondary">
          You can reserve a gift without an account. Reservations are hidden from {wishlist.owner}.
        </p>
      </header>

      {showBar && (
        <GuestBar
          name={shownName}
          claimCount={entries.length}
          onSaveName={saveName}
          onOpenLink={() => setLinkOpen(true)}
          onOpenClaims={() => {
            setDrawerError('');
            setClaimsOpen(true);
          }}
          linkButtonRef={linkButtonRef}
          claimsButtonRef={claimsButtonRef}
        />
      )}

      <main className="mx-auto max-w-5xl px-4 pb-8 pt-4">
        <div role="status" className="min-h-0">
          {status && (
            <p className="mb-4 rounded-lg border border-goblin-700/30 bg-goblin-50 p-3 text-center text-sm text-goblin-900 dark:border-goblin-400/30 dark:bg-goblin-950/40 dark:text-goblin-100">
              {status}
            </p>
          )}
        </div>

        {alertText && (
          <div role="alert" className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-red-600/50 bg-red-50 p-3 text-sm text-red-900 dark:bg-red-950/40 dark:text-red-200">
            <span>{alertText}</span>
            <button
              type="button"
              onClick={() => setAlertText('')}
              className="min-h-[44px] shrink-0 rounded-lg px-2 underline focus:outline-none focus-visible:ring-2 focus-visible:ring-red-600"
            >
              Dismiss
            </button>
          </div>
        )}

        {wishlist.items.length === 0 ? (
          <div className="py-16 text-center text-text-secondary">
            <ShoppingBag className="mx-auto mb-4 h-12 w-12" aria-hidden="true" />
            <p>No items on this wishlist yet.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            {wishlist.items.map((item) => (
              <GuestItemCard
                key={item.id}
                item={item}
                onReserve={(it) => {
                  setClaimError('');
                  setClaimTarget({ item: it, type: 'reserve' });
                }}
                onBought={(it) => {
                  setClaimError('');
                  setClaimTarget({ item: it, type: 'purchase' });
                }}
                onContribute={(it) => {
                  setContributeError('');
                  setContributeItem(it);
                }}
                onUndo={undoItem}
              />
            ))}
          </div>
        )}

        <p className="mt-12 text-center text-sm text-text-secondary">Powered by GiftGoblin</p>
      </main>

      <ClaimModal
        item={claimTarget?.item ?? null}
        claimType={claimTarget?.type ?? 'reserve'}
        knownName={name}
        busy={claimBusy}
        error={claimError}
        onConfirm={submitClaim}
        onClose={() => setClaimTarget(null)}
      />
      <ContributeModal
        item={contributeItem}
        knownName={name}
        busy={contributeBusy}
        error={contributeError}
        onConfirm={submitContribution}
        onClose={() => setContributeItem(null)}
      />
      <LinkSheet
        open={linkOpen}
        url={personalUrl}
        onClose={() => setLinkOpen(false)}
        onSaved={confirmedLink}
        returnFocusRef={linkButtonRef}
      />
      <MyClaimsDrawer
        open={claimsOpen}
        entries={entries}
        busyKey={undoBusyKey}
        error={drawerError || (contribsFailed ? 'We could not load your contributions. Please try again later.' : '')}
        confirming={confirmEntry !== null}
        onClose={() => setClaimsOpen(false)}
        onUndo={requestUndo}
        returnFocusRef={claimsButtonRef}
      />
      <ConfirmModal
        isOpen={confirmEntry !== null}
        onClose={() => setConfirmEntry(null)}
        onConfirm={() => confirmEntry && runUndo(confirmEntry)}
        title={confirmEntry?.kind === 'contribution' ? 'Undo your contribution?' : 'Undo your purchase?'}
        message={
          confirmEntry?.kind === 'contribution'
            ? `This removes your ${formatPrice(confirmEntry.amount ?? 0, confirmEntry.currency || 'USD')} contribution to ${confirmEntry.title}.`
            : `This removes your claim on ${confirmEntry?.title ?? 'this item'}. Others will see it as available again.`
        }
        confirmLabel="Undo"
        cancelLabel="Keep it"
        loading={confirmEntry !== null && undoBusyKey === confirmEntry.key}
      />
    </div>
  );
}
