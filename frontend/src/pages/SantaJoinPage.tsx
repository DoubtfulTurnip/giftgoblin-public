import { publicOrigin } from '../utils/serverConnection';
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { clsx } from 'clsx';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  Gift,
  Mail,
  PiggyBank,
  UserPlus,
  Users,
  UserRound,
} from 'lucide-react';
import api from '../services/api';
import { confettiCelebrate } from '../utils/confetti';
import { useAuth } from '../context/AuthContext';
import { Button, Card, CardContent } from '../components/ui';
import { PersonalLinkCard } from '../components/santa/PersonalLinkCard';
import { PinField } from '../components/santa/PinField';
import { formatPrice } from '../utils/currency';
import { getPeople, rememberPerson } from '../utils/santaPeople';
import { santaErrorMessage } from '../utils/santaErrors';
import { useSantaPageMeta } from '../utils/useSantaPageMeta';
import type { SantaJoinInfo, SantaJoinResult, SantaPerson } from '../types/santa';

type LoadState = 'loading' | 'notfound' | 'error' | 'ready';
type Mode = 'choose' | 'form' | 'success';

interface FieldErrors {
  name?: string;
  email?: string;
  pin?: string;
  form?: string;
}

interface Joined {
  name: string;
  token: string;
  url: string;
  hadEmail: boolean;
}

const NAME_MAX = 100;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const motionSafe = 'motion-reduce:transition-none motion-reduce:active:scale-100';
const inputClass =
  'block w-full min-h-[44px] rounded-lg border bg-surface-overlay px-3 py-2 text-base text-text-primary ' +
  'placeholder:text-text-muted focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500';

function Shell({ children, footer }: { children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="min-h-screen bg-surface text-text-primary flex flex-col">
      <main className="flex-1 w-full max-w-xl mx-auto px-4 pt-6 pb-8 space-y-5">
        <div className="flex items-center gap-2 text-sm text-text-secondary">
          <Gift className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
          <span className="font-display">GiftGoblin Secret Santa</span>
        </div>
        {children}
      </main>
      {footer}
    </div>
  );
}

function Message({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <Card>
      <CardContent className="space-y-4">
        <h1 ref={ref} tabIndex={-1} className="font-display text-2xl text-text-primary focus:outline-none">
          {title}
        </h1>
        <div className="space-y-3 text-base text-text-secondary">{children}</div>
        {action}
      </CardContent>
    </Card>
  );
}

function LoadingView() {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">Loading your invitation</span>
      <p className="text-sm text-text-secondary" aria-hidden="true">
        Loading your invitation
      </p>
      <div className="rounded-xl border border-border bg-surface-raised p-5 space-y-3 animate-pulse motion-reduce:animate-none">
        <div className="h-7 w-3/4 rounded bg-surface-overlay" />
        <div className="h-4 w-1/2 rounded bg-surface-overlay" />
        <div className="h-4 w-2/3 rounded bg-surface-overlay" />
        <div className="h-4 w-1/3 rounded bg-surface-overlay" />
      </div>
      <div className="rounded-xl border border-border bg-surface-raised p-5 space-y-3 animate-pulse motion-reduce:animate-none">
        <div className="h-11 rounded bg-surface-overlay" />
        <div className="h-11 rounded bg-surface-overlay" />
      </div>
    </div>
  );
}

function EventSummary({ info }: { info: SantaJoinInfo }) {
  const budget = info.budget != null ? formatPrice(info.budget, info.currency || 'GBP') : null;
  const people = `${info.joined_count} ${info.joined_count === 1 ? 'person' : 'people'} in so far`;
  return (
    <Card>
      <CardContent className="space-y-3">
        <div className="space-y-1">
          <h1 className="font-display text-2xl leading-tight text-text-primary">{info.name}</h1>
          {info.organiser_name && (
            <p className="text-sm text-text-secondary">Organised by {info.organiser_name}</p>
          )}
        </div>
        <ul className="space-y-2 text-sm text-text-primary">
          {budget && (
            <li className="flex items-center gap-2">
              <PiggyBank className="h-4 w-4 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
              <span>Budget {budget}</span>
            </li>
          )}
          <li className="flex items-center gap-2">
            <Users className="h-4 w-4 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
            <span>{people}</span>
          </li>
        </ul>
        {info.description && (
          <p className="whitespace-pre-line rounded-lg bg-surface-overlay p-3 text-sm text-text-secondary">
            {info.description}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

interface FieldProps {
  id: string;
  label: string;
  required?: boolean;
  helper?: string;
  error?: string;
  children: (describedBy: string | undefined) => ReactNode;
}

function Field({ id, label, required, helper, error, children }: FieldProps) {
  const helperId = `${id}-help`;
  const errorId = `${id}-error`;
  const describedBy = [helper ? helperId : '', error ? errorId : ''].filter(Boolean).join(' ') || undefined;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-text-primary">
        {label}
        {required && <span className="text-text-secondary font-normal"> (required)</span>}
      </label>
      {children(describedBy)}
      {helper && (
        <p id={helperId} className="text-sm text-text-secondary">
          {helper}
        </p>
      )}
      {error && (
        <p id={errorId} className="flex items-start gap-1.5 text-sm text-red-700 dark:text-red-400">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}

export function SantaJoinPage() {
  useSantaPageMeta();
  const { joinToken = '' } = useParams<{ joinToken: string }>();
  const { isAuthenticated, loading: authLoading, user } = useAuth();
  const uid = useId();

  const [state, setState] = useState<LoadState>('loading');
  const [info, setInfo] = useState<SantaJoinInfo | null>(null);
  const [mode, setMode] = useState<Mode>('form');
  const [modeChosen, setModeChosen] = useState(false);

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [likes, setLikes] = useState('');
  const [dislikes, setDislikes] = useState('');
  const [notes, setNotes] = useState('');
  const [usePin, setUsePin] = useState(false);
  const [pin, setPin] = useState('');
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [accountError, setAccountError] = useState('');
  const [alreadyIn, setAlreadyIn] = useState(false);

  const [joined, setJoined] = useState<Joined | null>(null);
  const [linkSaved, setLinkSaved] = useState(false);
  const [wantEmail, setWantEmail] = useState(false);
  const [emailSending, setEmailSending] = useState(false);
  const [emailSent, setEmailSent] = useState(false);
  const [emailError, setEmailError] = useState('');

  const summaryRef = useRef<HTMLDivElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const successRef = useRef<HTMLHeadingElement>(null);
  const focusSummary = useRef(false);
  const focusName = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setState('loading');
    api
      .santaGetJoin(joinToken)
      .then((data) => {
        if (cancelled) return;
        setInfo(data);
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setState((err as { response?: { status?: number } })?.response?.status === 404 ? 'notfound' : 'error');
      });
    return () => {
      cancelled = true;
    };
  }, [joinToken]);

  const showChoice = isAuthenticated && !modeChosen && mode !== 'success';
  const view: Mode = showChoice ? 'choose' : mode;

  useEffect(() => {
    if (focusSummary.current && summaryRef.current) {
      focusSummary.current = false;
      summaryRef.current.focus();
    }
    if (focusName.current && nameRef.current) {
      focusName.current = false;
      nameRef.current.focus();
    }
  });

  useEffect(() => {
    if (view === 'success') successRef.current?.focus();
  }, [view]);

  const finishJoin = useCallback(
    async (result: SantaJoinResult, hadEmail: boolean, userId?: number) => {
      setJoined({
        name: result.display_name,
        token: result.token,
        url: publicOrigin() + result.personal_path,
        hadEmail,
      });
      setLinkSaved(false);
      setWantEmail(false);
      setEmailSent(false);
      setEmailError('');
      setMode('success');
      confettiCelebrate();
      if (info) {
        rememberPerson({
          eventId: info.id,
          name: result.display_name,
          token: result.token,
          eventName: info.name,
          ...(userId !== undefined ? { userId } : {}),
        });
      }
    },
    [info]
  );

  const validate = (): FieldErrors => {
    const next: FieldErrors = {};
    const trimmed = name.trim();
    if (!trimmed) next.name = 'Tell us what to call you.';
    else if (trimmed.length > NAME_MAX) next.name = `Please keep your name under ${NAME_MAX} characters.`;
    if (email.trim() && !EMAIL_RE.test(email.trim())) next.email = 'That email address does not look right.';
    if (usePin && !/^\d{4}$/.test(pin)) next.pin = 'Choose a PIN with exactly 4 digits.';
    return next;
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const found = validate();
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusSummary.current = true;
      return;
    }
    setErrors({});
    setSubmitting(true);
    const trimmedEmail = email.trim();
    const about = { likes: likes.trim(), dislikes: dislikes.trim(), notes: notes.trim() };
    const hasAbout = Boolean(about.likes || about.dislikes || about.notes);
    try {
      const result = await api.santaJoin(joinToken, {
        display_name: name.trim(),
        email: isAuthenticated ? undefined : trimmedEmail || undefined,
        about: hasAbout ? about : undefined,
        pin: usePin ? pin : undefined,
      });
      await finishJoin(result, Boolean(trimmedEmail));
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      const message = santaErrorMessage(err, 'We could not add you. Please try again.');
      const next: FieldErrors = {};
      if (status === 409 && /already|surname/i.test(message) && !/not accepting/i.test(message)) next.name = message;
      else if (status === 422 && Array.isArray((err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail))
        next.email = 'Please check the email address.';
      else if (status === 422 && /email/i.test(message)) next.email = message;
      else if (status === 422 && /pin/i.test(message)) next.pin = message;
      else next.form = message;
      if (status === 409 && /not accepting/i.test(message)) setInfo((prev) => (prev ? { ...prev, join_open: false } : prev));
      setErrors(next);
      focusSummary.current = true;
    } finally {
      setSubmitting(false);
    }
  };

  const joinWithAccount = async () => {
    if (submitting) return;
    setSubmitting(true);
    setAccountError('');
    setAlreadyIn(false);
    const displayName = (user?.full_name || user?.username || '').trim();
    try {
      const result = await api.santaJoin(joinToken, { display_name: displayName, as_account: true });
      await finishJoin(result, false, user?.id);
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 409) setAlreadyIn(true);
      setAccountError(santaErrorMessage(err, 'We could not add you. Please try again.'));
    } finally {
      setSubmitting(false);
    }
  };

  const markSaved = async () => {
    if (!joined) return;
    try {
      await api.santaLinkSaved(joined.token);
    } catch {
      // Best effort: the confirmation is shown either way.
    }
    setLinkSaved(true);
  };

  const sendEmail = async () => {
    if (!joined || emailSending) return;
    setEmailSending(true);
    setEmailError('');
    try {
      await api.santaEmailLink(joined.token);
      setEmailSent(true);
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      setEmailError(
        status === 429
          ? 'You have asked for this a few times. Try again later.'
          : santaErrorMessage(err, status === 503 ? 'Email is not set up on this site.' : 'We could not send that email.')
      );
    } finally {
      setEmailSending(false);
    }
  };

  const addSomeoneElse = () => {
    setName('');
    setEmail('');
    setLikes('');
    setDislikes('');
    setNotes('');
    setUsePin(false);
    setPin('');
    setErrors({});
    setJoined(null);
    setModeChosen(true);
    setMode('form');
    focusName.current = true;
  };

  if (state === 'loading' || authLoading) {
    return (
      <Shell>
        <LoadingView />
      </Shell>
    );
  }

  if (state === 'notfound') {
    return (
      <Shell>
        <Message title="We could not find that invitation">
          <p>The link may have been copied incorrectly, or the organiser has made a new one.</p>
          <p>Ask whoever invited you to send the link again.</p>
        </Message>
      </Shell>
    );
  }

  if (state === 'error' || !info) {
    return (
      <Shell>
        <Message
          title="We could not load this invitation"
          action={
            <Button type="button" className={clsx('min-h-[44px]', motionSafe)} onClick={() => window.location.reload()}>
              Try again
            </Button>
          }
        >
          <p>Check your connection and try again.</p>
        </Message>
      </Shell>
    );
  }

  if (view === 'success' && joined) {
    return (
      <Shell>
        <div className="space-y-5">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-1 h-7 w-7 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
            <div className="space-y-1">
              <h1
                ref={successRef}
                tabIndex={-1}
                className="font-display text-2xl text-text-primary focus:outline-none"
              >
                You're in, {joined.name}.
              </h1>
              <p className="text-text-secondary">
                You have joined {info.name}. Save your personal link so you can come back to it.
              </p>
            </div>
          </div>

          <PersonalLinkCard url={joined.url} onSaved={markSaved} />

          {linkSaved && (
            <div
              role="status"
              className="flex items-start gap-2 rounded-lg border border-goblin-600/40 bg-goblin-50 p-3 text-sm text-goblin-900 dark:bg-goblin-950/40 dark:text-goblin-200"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Lovely. Your link is saved. Come back to it any time to see how things are going.</span>
            </div>
          )}

          {joined.hadEmail && (
            <Card>
              <CardContent className="space-y-3">
                <label className="flex min-h-[44px] cursor-pointer items-start gap-3">
                  <input
                    type="checkbox"
                    checked={wantEmail}
                    onChange={(e) => setWantEmail(e.target.checked)}
                    className="mt-1 h-5 w-5 shrink-0 accent-goblin-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-goblin-500"
                  />
                  <span className="space-y-1">
                    <span className="flex items-center gap-1.5 font-medium text-text-primary">
                      <Mail className="h-4 w-4" aria-hidden="true" />
                      Email me my link
                    </span>
                    <span className="block text-sm text-red-700 dark:text-red-400">
                      Only tick this if nobody else reads this inbox.
                    </span>
                  </span>
                </label>
                {wantEmail && (
                  <Button
                    type="button"
                    variant="secondary"
                    className={clsx('min-h-[44px]', motionSafe)}
                    onClick={sendEmail}
                    loading={emailSending}
                    disabled={emailSent}
                  >
                    {emailSent ? 'Sent' : 'Send'}
                  </Button>
                )}
                <div aria-live="polite" className="text-sm">
                  {emailSent && <p className="text-goblin-800 dark:text-goblin-300">We have emailed your link.</p>}
                  {emailError && <p className="text-red-700 dark:text-red-400">{emailError}</p>}
                </div>
              </CardContent>
            </Card>
          )}

          <div className="flex flex-col gap-3 sm:flex-row">
            <Link
              to={`/santa/me/${joined.token}`}
              className={clsx(
                'inline-flex min-h-[44px] flex-1 items-center justify-center rounded-lg bg-goblin-700 px-4 py-2 text-base font-medium text-white',
                'hover:bg-goblin-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
                motionSafe
              )}
            >
              Open my page
            </Link>
            <Button
              type="button"
              variant="secondary"
              className={clsx('min-h-[44px] flex-1 gap-2', motionSafe)}
              onClick={addSomeoneElse}
            >
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Add someone else on this device
            </Button>
          </div>
        </div>
      </Shell>
    );
  }

  if (!info.join_open) {
    const remembered: SantaPerson | undefined = getPeople().find((p) => p.eventId === info.id);
    const organiser = info.organiser_name || 'the organiser';
    return (
      <Shell>
        <Message title="Joining has closed">
          {info.status === 'ended' ? (
            <p>This Secret Santa has ended.</p>
          ) : info.status !== 'pending' ? (
            <p>The draw has already happened. Ask {organiser} to add you.</p>
          ) : (
            <p>Joining is closed for now. Ask {organiser} to add you.</p>
          )}
          {remembered && (
            <p className="text-text-primary">You are already in as {remembered.name}.</p>
          )}
        </Message>
        {remembered && (
          <Link
            to={`/santa/me/${remembered.token}`}
            className={clsx(
              'inline-flex min-h-[44px] w-full items-center justify-center rounded-lg bg-goblin-700 px-4 py-2 text-base font-medium text-white',
              'hover:bg-goblin-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
              motionSafe
            )}
          >
            Open my page
          </Link>
        )}
      </Shell>
    );
  }

  if (view === 'choose') {
    const accountName = (user?.full_name || user?.username || 'your account').trim();
    return (
      <Shell>
        <EventSummary info={info} />
        <div className="space-y-3">
          <h2 className="font-display text-lg text-text-primary">How would you like to join?</h2>
          <button
            type="button"
            onClick={joinWithAccount}
            disabled={submitting}
            aria-busy={submitting}
            className={clsx(
              'flex min-h-[44px] w-full items-start gap-3 rounded-xl border border-border bg-surface-raised p-4 text-left',
              'hover:border-goblin-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 disabled:opacity-60',
              motionSafe
            )}
          >
            <UserRound className="mt-0.5 h-5 w-5 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
            <span>
              <span className="block font-medium text-text-primary">Join as {accountName}</span>
              <span className="block text-sm text-text-secondary">Your GiftGoblin account</span>
            </span>
          </button>
          <button
            type="button"
            onClick={() => setModeChosen(true)}
            disabled={submitting}
            className={clsx(
              'flex min-h-[44px] w-full items-start gap-3 rounded-xl border border-border bg-surface-raised p-4 text-left',
              'hover:border-goblin-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 disabled:opacity-60',
              motionSafe
            )}
          >
            <UserPlus className="mt-0.5 h-5 w-5 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
            <span>
              <span className="block font-medium text-text-primary">Join as someone else</span>
              <span className="block text-sm text-text-secondary">Use a different name, for example on a shared device</span>
            </span>
          </button>
          <div aria-live="polite">
            {accountError && (
              <p className="flex items-start gap-1.5 text-sm text-red-700 dark:text-red-400">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  {accountError}
                  {alreadyIn && /already joined/i.test(accountError) && (
                    <>
                      {' '}
                      <Link to="/groups" className="underline font-medium">
                        Go to my groups
                      </Link>
                    </>
                  )}
                </span>
              </p>
            )}
          </div>
        </div>
      </Shell>
    );
  }

  const nameId = `${uid}-name`;
  const emailId = `${uid}-email`;
  const likesId = `${uid}-likes`;
  const dislikesId = `${uid}-dislikes`;
  const notesId = `${uid}-notes`;
  const pinToggleId = `${uid}-pin-toggle`;
  const pinId = `${uid}-pin`;
  const errorEntries: Array<{ id: string; text: string }> = [];
  if (errors.name) errorEntries.push({ id: nameId, text: errors.name });
  if (errors.email) errorEntries.push({ id: emailId, text: errors.email });
  if (errors.pin) errorEntries.push({ id: pinId, text: errors.pin });
  if (errors.form) errorEntries.push({ id: '', text: errors.form });

  return (
    <div className="min-h-screen bg-surface text-text-primary">
      <style>{'html { scroll-padding-bottom: 6rem; }'}</style>
      <form onSubmit={submit} noValidate aria-busy={submitting} className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
        <main className="flex-1 space-y-5 px-4 pt-6 pb-8">
          <div className="flex items-center gap-2 text-sm text-text-secondary">
            <Gift className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
            <span className="font-display">GiftGoblin Secret Santa</span>
          </div>

          <EventSummary info={info} />

          {errorEntries.length > 0 && (
            <div
              ref={summaryRef}
              tabIndex={-1}
              role="alert"
              className="rounded-lg border border-red-600/50 bg-red-50 p-4 text-sm text-red-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-600 dark:bg-red-950/40 dark:text-red-200"
            >
              <p className="font-medium">
                {errorEntries.length === 1 ? 'There is one thing to fix' : 'There are a few things to fix'}
              </p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {errorEntries.map((entry) => (
                  <li key={entry.text}>
                    {entry.id ? (
                      <a
                        href={`#${entry.id}`}
                        className="underline"
                        onClick={(ev) => {
                          ev.preventDefault();
                          document.getElementById(entry.id)?.focus();
                        }}
                      >
                        {entry.text}
                      </a>
                    ) : (
                      entry.text
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <Card>
            <CardContent className="space-y-5">
              <Field id={nameId} label="What should we call you?" required error={errors.name}>
                {(describedBy) => (
                  <input
                    ref={nameRef}
                    id={nameId}
                    type="text"
                    value={name}
                    maxLength={NAME_MAX}
                    autoComplete="name"
                    onChange={(e) => setName(e.target.value)}
                    aria-invalid={errors.name ? true : undefined}
                    aria-describedby={describedBy}
                    className={clsx(inputClass, errors.name ? 'border-red-500' : 'border-border focus:border-goblin-500')}
                  />
                )}
              </Field>

              {!isAuthenticated && (
              <Field
                id={emailId}
                label="Email (optional)"
                helper="Only used for reminders and so the organiser can reach you. We never email who you got."
                error={errors.email}
              >
                {(describedBy) => (
                  <input
                    id={emailId}
                    type="email"
                    inputMode="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    aria-invalid={errors.email ? true : undefined}
                    aria-describedby={describedBy}
                    className={clsx(inputClass, errors.email ? 'border-red-500' : 'border-border focus:border-goblin-500')}
                  />
                )}
              </Field>
              )}

              <details className="group rounded-lg border border-border">
                <summary
                  className={clsx(
                    'flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 py-2 font-medium text-text-primary',
                    'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 [&::-webkit-details-marker]:hidden'
                  )}
                >
                  Help your Santa (optional)
                  <ChevronDown
                    className="h-4 w-4 shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none"
                    aria-hidden="true"
                  />
                </summary>
                <div className="space-y-4 border-t border-border p-3">
                  <p className="text-sm text-text-secondary">
                    Tell your Santa what you like. You can add this later.
                  </p>
                  <Field id={likesId} label="Things I like">
                    {() => (
                      <textarea
                        id={likesId}
                        rows={2}
                        maxLength={500}
                        value={likes}
                        onChange={(e) => setLikes(e.target.value)}
                        className={clsx(inputClass, 'border-border focus:border-goblin-500')}
                      />
                    )}
                  </Field>
                  <Field id={dislikesId} label="Things I do not like">
                    {() => (
                      <textarea
                        id={dislikesId}
                        rows={2}
                        maxLength={500}
                        value={dislikes}
                        onChange={(e) => setDislikes(e.target.value)}
                        className={clsx(inputClass, 'border-border focus:border-goblin-500')}
                      />
                    )}
                  </Field>
                  <Field id={notesId} label="Anything else">
                    {() => (
                      <textarea
                        id={notesId}
                        rows={2}
                        maxLength={500}
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        className={clsx(inputClass, 'border-border focus:border-goblin-500')}
                      />
                    )}
                  </Field>
                </div>
              </details>

              <div className="space-y-3">
                <label htmlFor={pinToggleId} className="flex min-h-[44px] cursor-pointer items-start gap-3">
                  <input
                    id={pinToggleId}
                    type="checkbox"
                    role="switch"
                    checked={usePin}
                    onChange={(e) => {
                      setUsePin(e.target.checked);
                      if (!e.target.checked) setPin('');
                    }}
                    className="mt-1 h-5 w-5 shrink-0 accent-goblin-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-goblin-500"
                  />
                  <span>
                    <span className="block font-medium text-text-primary">Protect my result with a PIN</span>
                    <span className="block text-sm text-text-secondary">Handy if you share a phone</span>
                  </span>
                </label>
                {usePin && <PinField id={pinId} value={pin} onChange={setPin} error={errors.pin} quietError />}
              </div>
            </CardContent>
          </Card>
        </main>

        <div className="sticky bottom-0 border-t border-border bg-surface/95 px-4 pt-3 backdrop-blur pb-[env(safe-area-inset-bottom)]">
          <Button
            type="submit"
            size="lg"
            loading={submitting}
            aria-busy={submitting}
            className={clsx('mb-3 min-h-[48px] w-full !bg-goblin-700 hover:!bg-goblin-600', motionSafe)}
          >
            Join Secret Santa
          </Button>
        </div>
      </form>
    </div>
  );
}
