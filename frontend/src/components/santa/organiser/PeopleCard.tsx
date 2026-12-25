import { useRef, useState } from 'react';
import { clsx } from 'clsx';
import { Check, Clock, KeyRound, Mail, MinusCircle, Pencil, Trash2, User, UserSearch } from 'lucide-react';
import api from '../../../services/api';
import { Button, ConfirmModal } from '../../ui';
import { motionSafe } from '../santaForm';
import { AddPersonForm } from './AddPersonForm';
import { EditPersonModal } from './EditPersonModal';
import { OneTimeLinkModal } from './OneTimeLinkModal';
import type { OneTimeLink } from './OneTimeLinkModal';
import { ErrorLine, SectionCard, inviteUrl, useAnnounce, peopleIn, plural, sourceLabel } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaOverview, SantaParticipantSummary } from '../../../types/santa';

interface PeopleCardProps {
  groupId: number;
  overview: SantaOverview;
  onChanged: () => void;
}

const chip = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm font-medium';

export function PeopleCard({ groupId, overview, onChanged }: PeopleCardProps) {
  const { event, participants } = overview;
  const pending = event.status === 'pending';
  const inCount = peopleIn(participants).length;
  const [editing, setEditing] = useState<SantaParticipantSummary | null>(null);
  const [removing, setRemoving] = useState<SantaParticipantSummary | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [link, setLink] = useState<OneTimeLink | null>(null);
  const [linkBusy, setLinkBusy] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [checking, setChecking] = useState(false);
  const announce = useAnnounce();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);
  // Where focus goes when the link modal closes, set before it opens.
  const linkReturn = useRef<HTMLElement | null>(null);

  const newLink = async (p: SantaParticipantSummary, trigger: HTMLElement) => {
    linkReturn.current = trigger;
    setLinkBusy(p.id);
    setError('');
    setNotice('');
    try {
      const { personal_path } = await api.regenerateSantaLink(groupId, event.id, p.id);
      setLink({ name: p.display_name, url: inviteUrl(personal_path), kind: 'renewed' });
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not make a new link. Please try again.'));
    } finally {
      setLinkBusy(null);
    }
  };

  const emailLink = async (p: SantaParticipantSummary) => {
    setLinkBusy(p.id);
    setError('');
    try {
      await api.emailSantaLink(groupId, event.id, p.id);
      announce(`A new link was emailed to ${p.display_name}.`);
      setNotice(`A new link was emailed to ${p.display_name}. Their old link no longer works.`);
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not email that link. Please try again.'));
    } finally {
      setLinkBusy(null);
    }
  };

  const remove = async () => {
    if (!removing) return;
    setRemoveBusy(true);
    setError('');
    try {
      await api.deleteSantaParticipant(groupId, event.id, removing.id);
      setRemoving(null);
      onChanged();
    } catch (err) {
      setRemoving(null);
      setError(santaErrorMessage(err, 'We could not remove them. Please try again.'));
    } finally {
      setRemoveBusy(false);
    }
  };

  const checkAccounts = async () => {
    setChecking(true);
    setError('');
    try {
      const { linked } = await api.linkSantaAccounts(groupId, event.id);
      onChanged();
      announce(linked > 0 ? `${plural(linked, 'person', 'people')} linked to a GiftGoblin account.` : 'No new accounts found.');
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not check for accounts. Please try again.'));
    } finally {
      setChecking(false);
    }
  };

  const closeLink = () => setLink(null);
  const added = (next: OneTimeLink) => {
    // Ready for the next person once the modal closes.
    linkReturn.current = nameInputRef.current;
    setLink(next);
    onChanged();
  };

  return (
    <SectionCard
      ref={headingRef}
      title="People"
      intro={
        pending
          ? `${plural(inCount, 'person', 'people')} in. Add anyone who has not got the link.`
          : `${plural(inCount, 'person', 'people')} in.`
      }
    >
      <ErrorLine message={error} />
      {notice && <p className="text-base text-goblin-800 dark:text-goblin-300">{notice}</p>}
      {participants.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border p-4 text-base text-text-secondary">
          Nobody has joined yet. Share the invite link above, or add someone yourself below.
        </p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface-raised">
          {participants.map((p) => {
            const isIn = p.status === 'in';
            const unlinked = p.source !== 'member';
            return (
              <li key={p.id} className="space-y-2 px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                  <span className="min-w-0 break-words text-base font-medium text-text-primary">{p.display_name}</span>
                  <span className="flex flex-wrap items-center gap-2">
                    <span
                      className={clsx(
                        chip,
                        p.source === 'member' || p.has_account
                          ? 'border-goblin-700 bg-goblin-700 text-white dark:border-goblin-400 dark:bg-goblin-500 dark:text-goblin-950'
                          : 'border-border bg-surface-overlay text-text-primary'
                      )}
                    >
                      {sourceLabel(p.source === 'member' || p.has_account ? 'member' : p.source)}
                    </span>
                    <span
                      className={clsx(
                        chip,
                        isIn
                          ? 'border-goblin-200 bg-goblin-100 text-goblin-800 dark:border-goblin-800/40 dark:bg-goblin-950/60 dark:text-goblin-300'
                          : 'border-border bg-surface-overlay text-text-secondary'
                      )}
                    >
                      {isIn ? <Check className="h-4 w-4" aria-hidden="true" /> : <MinusCircle className="h-4 w-4" aria-hidden="true" />}
                      {isIn ? 'In' : 'Opted out'}
                    </span>
                  </span>
                </div>
                <div className="space-y-1.5">
                  <p className="flex items-start gap-1.5 break-all text-sm text-text-secondary">
                    <Mail className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span className={clsx(!p.email && 'italic')}>
                      {p.email ?? (p.account ? 'Uses their account email' : 'No email address')}
                    </span>
                  </p>
                  {p.account?.username && (
                    <p>
                      <span className="inline-flex max-w-full items-center gap-1.5 rounded-full border-2 border-goblin-700 bg-goblin-700 px-3 py-1 text-sm font-semibold text-white dark:border-goblin-400 dark:bg-goblin-500 dark:text-goblin-950">
                        <User className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span className="sr-only">Linked to GiftGoblin account {p.account.username}</span>
                        <span aria-hidden="true" className="min-w-0 break-all">
                          Linked: {p.account.username}
                        </span>
                      </span>
                    </p>
                  )}
                </div>
                {pending && isIn && unlinked && (
                  <p className={clsx('flex items-center gap-1.5 text-sm', p.opened ? 'text-text-secondary' : 'text-amber-800 dark:text-amber-300')}>
                    {p.opened ? <Check className="h-4 w-4" aria-hidden="true" /> : <Clock className="h-4 w-4" aria-hidden="true" />}
                    {p.opened ? 'Has opened their page' : 'Not opened yet'}
                  </p>
                )}
                {(pending || (unlinked && event.status === 'drawn')) && (
                  <div className="flex flex-wrap gap-x-1 gap-y-0 -ml-3">
                    {pending && (
                      <Button type="button" variant="ghost" size="sm" className={clsx('min-h-[44px] gap-1.5', motionSafe)} onClick={() => setEditing(p)}>
                        <Pencil className="h-4 w-4" aria-hidden="true" />
                        Edit<span className="sr-only"> {p.display_name}</span>
                      </Button>
                    )}
                    {unlinked && (
                      <Button type="button" variant="ghost" size="sm" className={clsx('min-h-[44px] gap-1.5', motionSafe)} onClick={(e) => newLink(p, e.currentTarget)} loading={linkBusy === p.id}>
                        <KeyRound className="h-4 w-4" aria-hidden="true" />
                        New link<span className="sr-only"> for {p.display_name}</span>
                      </Button>
                    )}
                    {unlinked && p.email && (
                      <Button type="button" variant="ghost" size="sm" className={clsx('min-h-[44px] gap-1.5', motionSafe)} onClick={() => emailLink(p)} loading={linkBusy === p.id}>
                        <Mail className="h-4 w-4" aria-hidden="true" />
                        Email new link<span className="sr-only"> to {p.display_name}</span>
                      </Button>
                    )}
                    {pending && (
                      <Button type="button" variant="danger-ghost" size="sm" className={clsx('min-h-[44px] gap-1.5', motionSafe)} onClick={() => setRemoving(p)}>
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                        Remove<span className="sr-only"> {p.display_name}</span>
                      </Button>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <div className="space-y-1.5">
        <Button type="button" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} aria-describedby="check-accounts-help" onClick={checkAccounts} loading={checking}>
          <UserSearch className="h-4 w-4" aria-hidden="true" />
          Check for accounts
        </Button>
        <p id="check-accounts-help" className="text-sm text-text-secondary">
          Links people to GiftGoblin accounts using the email they entered.
        </p>
      </div>

      {pending && (
        <AddPersonForm groupId={groupId} eventId={event.id} onAdded={added} nameInputRef={nameInputRef} />
      )}

      <EditPersonModal person={editing} groupId={groupId} eventId={event.id} onClose={() => setEditing(null)} onSaved={onChanged} />
      <OneTimeLinkModal link={link} onClose={closeLink} returnFocusRef={linkReturn} />
      <ConfirmModal
        isOpen={removing !== null}
        onClose={() => setRemoving(null)}
        onConfirm={remove}
        title={removing ? `Remove ${removing.display_name}?` : 'Remove'}
        message={
          removing?.source === 'member'
            ? `${removing.display_name} will be taken out of this Secret Santa. Any rules that mention them are removed too. This cannot be undone.`
            : `${removing?.display_name ?? 'They'} will be taken out of this Secret Santa and their personal link will stop working. Any rules that mention them are removed too. This cannot be undone.`
        }
        confirmLabel="Remove"
        cancelLabel="Keep them"
        loading={removeBusy}
        returnFocusRef={headingRef}
      />
    </SectionCard>
  );
}
