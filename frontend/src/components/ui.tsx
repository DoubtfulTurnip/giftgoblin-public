import { createPortal } from 'react-dom';
import React from 'react';
import { clsx } from 'clsx';
import { X } from 'lucide-react';
const FALLBACK_AVATAR = '/fav.png';

// ─── UserAvatar ─────────────────────────────────────────────────────────────

interface UserAvatarProps {
  avatarUrl?: string | null;
  email?: string | null;
  name?: string | null;
  size?: 'xs' | 'sm' | 'md' | 'lg';
  className?: string;
}

const avatarSizes = {
  xs: 'h-6 w-6 text-[10px]',
  sm: 'h-8 w-8 text-xs',
  md: 'h-10 w-10 text-sm',
  lg: 'h-12 w-12 text-base',
};

export function UserAvatar({ avatarUrl, email, name, size = 'sm', className }: UserAvatarProps) {
  const initials = name
    ? name.split(' ').map(p => p[0]).join('').slice(0, 2).toUpperCase()
    : email
    ? email[0].toUpperCase()
    : '?';

  const src = avatarUrl || (email ? FALLBACK_AVATAR : null);

  return src ? (
    <img
      src={src}
      referrerPolicy="no-referrer"
      alt={name || email || 'User'}
      onError={(e) => {
        // If custom avatar fails, fall back to the local image; if it fails, show initials div
        const img = e.target as HTMLImageElement;
        if (email && img.getAttribute('src') !== FALLBACK_AVATAR) {
          img.src = FALLBACK_AVATAR;
        } else {
          img.style.display = 'none';
          img.nextElementSibling?.removeAttribute('style');
        }
      }}
      className={clsx(
        'rounded-full object-cover flex-shrink-0',
        avatarSizes[size],
        className
      )}
    />
  ) : (
    <div
      className={clsx(
        'rounded-full flex-shrink-0 flex items-center justify-center font-medium',
        'bg-goblin-600 text-white',
        avatarSizes[size],
        className
      )}
    >
      {initials}
    </div>
  );
}

/** Darker primary fill that keeps 4.5:1 with white text. Use as a className override. */
export const primaryStrongClass = '!bg-goblin-700 hover:!bg-goblin-600';

// ─── Button ────────────────────────────────────────────────────────────────

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'danger-ghost';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  className,
  disabled,
  ...props
}, ref) {
  const baseStyles = [
    'inline-flex items-center justify-center font-medium rounded-lg',
    'transition-all duration-150 ease-premium',
    'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
    'disabled:opacity-40 disabled:cursor-not-allowed active:scale-[0.97]',
  ].join(' ');

  const variants = {
    primary:   'bg-goblin-600 text-white hover:bg-goblin-500 shadow-warm-sm hover:shadow-warm-md',
    secondary: 'bg-surface-overlay text-text-primary border border-border hover:bg-surface-raised',
    danger:    'bg-red-700 text-white hover:bg-red-600',
    ghost:     'text-text-secondary hover:text-text-primary hover:bg-surface-overlay',
    'danger-ghost': 'text-red-700 hover:bg-red-100 dark:text-red-400 dark:hover:bg-red-950/40',
  };

  const sizes = {
    sm: 'px-3 py-1.5 text-sm',
    md: 'px-4 py-2 text-base',
    lg: 'px-6 py-3 text-lg',
  };

  return (
    <button
      ref={ref}
      className={clsx(baseStyles, variants[variant], sizes[size], className)}
      disabled={disabled || loading}
      {...props}
    >
      {loading && (
        <svg className="animate-spin -ml-1 mr-2 h-4 w-4" fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
        </svg>
      )}
      {children}
    </button>
  );
});

// ─── Input ─────────────────────────────────────────────────────────────────

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export function Input({ label, error, className, id, ...props }: InputProps) {
  const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-xs font-medium text-text-secondary uppercase tracking-wide">
          {label}
        </label>
      )}
      <input
        id={inputId}
        className={clsx(
          'block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2',
          'text-text-primary placeholder:text-text-muted',
          'focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500',
          'transition-colors duration-150',
          error && 'border-red-500 focus:border-red-500 focus:ring-red-500',
          className
        )}
        {...props}
      />
      {error && <p className="text-sm text-red-400">{error}</p>}
    </div>
  );
}

// ─── Textarea ──────────────────────────────────────────────────────────────

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export function Textarea({ label, error, className, id, ...props }: TextareaProps) {
  const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-xs font-medium text-text-secondary uppercase tracking-wide">
          {label}
        </label>
      )}
      <textarea
        id={inputId}
        className={clsx(
          'block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2',
          'text-text-primary placeholder:text-text-muted',
          'focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500',
          'transition-colors duration-150',
          error && 'border-red-500 focus:border-red-500 focus:ring-red-500',
          className
        )}
        {...props}
      />
      {error && <p className="text-sm text-red-400">{error}</p>}
    </div>
  );
}

// ─── Select ────────────────────────────────────────────────────────────────

interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
  options: { value: string | number; label: string }[];
}

export function Select({ label, error, options, className, id, ...props }: SelectProps) {
  const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-xs font-medium text-text-secondary uppercase tracking-wide">
          {label}
        </label>
      )}
      <select
        id={inputId}
        className={clsx(
          'block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2',
          'text-text-primary',
          'focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500',
          'transition-colors duration-150',
          error && 'border-red-500 focus:border-red-500 focus:ring-red-500',
          className
        )}
        {...props}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {error && <p className="text-sm text-red-400">{error}</p>}
    </div>
  );
}

// ─── Card ──────────────────────────────────────────────────────────────────

interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  className?: string;
}

export function Card({ children, className, ...props }: CardProps) {
  return (
    <div
      className={clsx(
        'bg-surface-raised border border-border rounded-xl card-lift',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className }: CardProps) {
  return (
    <div className={clsx('px-5 py-4 border-b border-border-subtle', className)}>
      {children}
    </div>
  );
}

export function CardContent({ children, className }: CardProps) {
  return <div className={clsx('px-5 py-4', className)}>{children}</div>;
}

export function CardFooter({ children, className }: CardProps) {
  return (
    <div className={clsx('px-5 py-3 bg-surface border-t border-border-subtle', className)}>
      {children}
    </div>
  );
}

// ─── Badge ─────────────────────────────────────────────────────────────────

interface BadgeProps {
  children: React.ReactNode;
  variant?: 'default' | 'success' | 'warning' | 'danger' | 'info';
  className?: string;
}

export function Badge({ children, variant = 'default', className }: BadgeProps) {
  const variants = {
    default: 'bg-surface-overlay text-text-secondary border border-border',
    success: 'bg-goblin-100 text-goblin-700 border border-goblin-200 dark:bg-goblin-950/60 dark:text-goblin-400 dark:border-goblin-800/40',
    warning: 'bg-yellow-100 text-yellow-700 border border-yellow-200 dark:bg-yellow-950/40 dark:text-yellow-400 dark:border-yellow-800/30',
    danger:  'bg-red-100 text-red-700 border border-red-200 dark:bg-red-950/40 dark:text-red-400 dark:border-red-800/30',
    info:    'bg-blue-100 text-blue-700 border border-blue-200 dark:bg-blue-950/40 dark:text-blue-400 dark:border-blue-800/30',
  };

  return (
    <span
      className={clsx(
        'inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium',
        variants[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

// ─── Alert ─────────────────────────────────────────────────────────────────

interface AlertProps {
  children: React.ReactNode;
  variant?: 'success' | 'warning' | 'error' | 'info';
  className?: string;
}

export function Alert({ children, variant = 'info', className }: AlertProps) {
  const variants = {
    success: 'bg-goblin-950/40 border-goblin-800/40 text-goblin-300',
    warning: 'bg-yellow-950/40 border-yellow-800/30 text-yellow-300',
    error:   'bg-red-950/40 border-red-800/30 text-red-300',
    info:    'bg-blue-950/40 border-blue-800/30 text-blue-300',
  };

  return (
    <div className={clsx('rounded-lg border p-4 text-sm', variants[variant], className)}>
      {children}
    </div>
  );
}

// ─── LoadingSpinner ────────────────────────────────────────────────────────

interface LoadingSpinnerProps {
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function LoadingSpinner({ size = 'md', className }: LoadingSpinnerProps) {
  const sizes = {
    sm: 'h-4 w-4',
    md: 'h-8 w-8',
    lg: 'h-12 w-12',
  };

  return (
    <svg
      className={clsx('animate-spin text-goblin-500', sizes[size], className)}
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
      />
    </svg>
  );
}

// ─── Modal ─────────────────────────────────────────────────────────────────

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
  /** Where focus goes on close. Falls back to whatever opened the modal. */
  returnFocusRef?: React.RefObject<HTMLElement | null>;
}

const FOCUSABLE_SELECTORS = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({ isOpen, onClose, title, children, returnFocusRef }: ModalProps) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const titleId = React.useId();
  const returnRef = React.useRef(returnFocusRef);
  returnRef.current = returnFocusRef;
  const onCloseRef = React.useRef(onClose);
  onCloseRef.current = onClose;
  // Read what opened the modal while rendering: an autoFocus field inside the modal takes focus
  // during commit, before any effect runs, and would otherwise be mistaken for the opener.
  const openerRef = React.useRef<HTMLElement | null>(null);
  if (!isOpen) openerRef.current = null;
  else if (!openerRef.current) openerRef.current = document.activeElement as HTMLElement | null;

  React.useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab' && containerRef.current) {
        const focusable = Array.from(containerRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTORS));
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey) {
          if (document.activeElement === first) { e.preventDefault(); last.focus(); }
        } else {
          if (document.activeElement === last) { e.preventDefault(); first.focus(); }
        }
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    // Remember what opened the modal so focus can go back to it on close
    const opener = openerRef.current;
    // Focus first focusable element when modal opens
    const firstFocusable = containerRef.current?.querySelector<HTMLElement>(FOCUSABLE_SELECTORS);
    firstFocusable?.focus();

    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      const target = returnRef.current?.current;
      if (target && target.isConnected) target.focus();
      else if (opener && opener !== document.body && opener.isConnected) opener.focus();
    };
  }, [isOpen]); // onClose is intentionally excluded — stored in ref to avoid re-triggering focus on every render

  if (!isOpen) return null;

  // Portal to the body so a parent with a transform or filter cannot trap the overlay.
  return createPortal(
    <div className="fixed inset-0 z-50 overflow-y-auto">
      <div className="flex min-h-screen items-center justify-center p-4">
        <div
          className="fixed inset-0 bg-ink-950/60 backdrop-blur-sm"
          onClick={onClose}
        />
        <div
          ref={containerRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby={title ? titleId : undefined}
          className="relative bg-surface border border-border rounded-2xl shadow-warm-lg max-w-lg w-full"
        >
          {title && (
            <div className="px-6 py-4 border-b border-border-subtle flex items-center justify-between">
              <h3 id={titleId} className="font-display text-lg font-bold text-text-primary">{title}</h3>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close"
                className="-mr-3 inline-flex h-11 w-11 items-center justify-center rounded-lg text-text-muted hover:text-text-primary transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          )}
          <div className="p-6">{children}</div>
        </div>
      </div>
    </div>,
    document.body
  );
}

// ─── ConfirmModal ──────────────────────────────────────────────────────────

interface ConfirmModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  message: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  returnFocusRef?: React.RefObject<HTMLElement | null>;
  variant?: 'danger' | 'default';
  loading?: boolean;
}

export function ConfirmModal({
  isOpen,
  onClose,
  onConfirm,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  returnFocusRef,
  variant = 'danger',
  loading = false,
}: ConfirmModalProps) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title={title} returnFocusRef={returnFocusRef}>
      <div className="text-sm text-text-secondary mb-6 space-y-3">{typeof message === 'string' ? <p>{message}</p> : message}</div>
      <div className="flex gap-3 justify-end">
        <Button variant="secondary" onClick={onClose} disabled={loading}>
          {cancelLabel}
        </Button>
        <Button
          variant={variant === 'danger' ? 'danger' : 'primary'}
          className={variant === 'danger' ? undefined : primaryStrongClass}
          onClick={onConfirm}
          loading={loading}
        >
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}

// ─── ProgressBar ───────────────────────────────────────────────────────────

interface ProgressBarProps {
  value: number;
  max?: number;
  className?: string;
}

export function ProgressBar({ value, max = 100, className }: ProgressBarProps) {
  const percentage = Math.min((value / max) * 100, 100);

  return (
    <div className={clsx('w-full bg-surface-overlay rounded-full h-1.5', className)}>
      <div
        className="bg-gradient-to-r from-goblin-500 to-goblin-400 h-1.5 rounded-full transition-all duration-500"
        style={{ width: `${percentage}%` }}
      />
    </div>
  );
}

// ─── PageHeader ────────────────────────────────────────────────────────────

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}

export function PageHeader({ title, subtitle, action }: PageHeaderProps) {
  return (
    <div className="flex items-start justify-between gap-4 mb-10">
      <div>
        <h1 className="font-display text-3xl font-bold text-text-primary tracking-tight leading-tight">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1.5 text-sm text-text-secondary">{subtitle}</p>
        )}
      </div>
      {action && <div className="flex-shrink-0 mt-1">{action}</div>}
    </div>
  );
}

// ─── EmptyState ────────────────────────────────────────────────────────────

interface EmptyStateProps {
  icon: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="text-center py-16">
      <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-surface-overlay border border-border mb-4">
        <span className="text-3xl">{icon}</span>
      </div>
      <h3 className="text-base font-semibold text-text-primary">{title}</h3>
      <p className="mt-1.5 text-sm text-text-secondary max-w-xs mx-auto">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

// ─── Toast ─────────────────────────────────────────────────────────────────

interface ToastItem {
  id: string;
  icon?: string;
  message: string;
  label?: string;
  variant?: 'default' | 'achievement';
  duration?: number;
}

interface ToastProps {
  toast: ToastItem;
  onClose: (id: string) => void;
}

export function Toast({ toast, onClose }: ToastProps) {
  const duration = toast.duration ?? (toast.variant === 'achievement' ? 7000 : 5000);
  React.useEffect(() => {
    const timer = setTimeout(() => onClose(toast.id), duration);
    return () => clearTimeout(timer);
  }, [toast.id, onClose, duration]);

  const isAchievement = toast.variant === 'achievement';
  const label = toast.label ?? (isAchievement ? 'Achievement Unlocked' : '');

  return (
    <div className={`flex items-start gap-3 rounded-xl shadow-warm-lg p-4 min-w-72 max-w-sm animate-slide-up-sm ${
      isAchievement
        ? 'bg-gradient-to-br from-yellow-950/90 to-surface-overlay border-2 border-yellow-500/60 ring-2 ring-yellow-400/20'
        : 'bg-surface-overlay border border-border'
    }`}>
      {toast.icon && (
        <span className={`flex-shrink-0 ${isAchievement ? 'text-2xl' : 'text-xl'}`}>{toast.icon}</span>
      )}
      <div className="flex-1 min-w-0">
        {label && (
          <p className={`text-xs font-semibold uppercase tracking-widest ${isAchievement ? 'text-yellow-400' : 'text-goblin-400'}`}>{label}</p>
        )}
        <p className={`text-sm text-text-primary ${label ? 'mt-0.5' : ''} ${isAchievement ? 'font-medium' : ''}`}>{toast.message}</p>
      </div>
      <button onClick={() => onClose(toast.id)} className="text-text-muted hover:text-text-primary flex-shrink-0 transition-colors">
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}

export function ToastContainer({ toasts, onClose }: { toasts: ToastItem[]; onClose: (id: string) => void }) {
  if (toasts.length === 0) return null;
  return (
    <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2">
      {toasts.map(t => <Toast key={t.id} toast={t} onClose={onClose} />)}
    </div>
  );
}
