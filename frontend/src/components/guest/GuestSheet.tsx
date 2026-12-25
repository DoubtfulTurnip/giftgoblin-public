import { useEffect, useId, useRef } from 'react';
import type { ReactNode, RefObject } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

interface GuestSheetProps {
  open: boolean;
  onClose: () => void;
  title: string;
  /** Tapping the dimmed background does nothing while locked. */
  locked?: boolean;
  /** Hide the close button (used while the person still has to choose what to do). */
  hideClose?: boolean;
  /** Set while another dialog sits on top, so Escape and Tab belong to that one. */
  suspendKeys?: boolean;
  returnFocusRef?: RefObject<HTMLElement | null>;
  /** Called when focus should return to the heading, for example after a row disappears. */
  headingRef?: RefObject<HTMLHeadingElement>;
  children: ReactNode;
}

/** A labelled dialog that rises from the bottom of the screen. */
export function GuestSheet({
  open,
  onClose,
  title,
  locked = false,
  hideClose = false,
  suspendKeys = false,
  returnFocusRef,
  headingRef,
  children,
}: GuestSheetProps) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const ownHeadingRef = useRef<HTMLHeadingElement>(null);
  const heading = headingRef ?? ownHeadingRef;
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const suspendRef = useRef(suspendKeys);
  suspendRef.current = suspendKeys;
  const returnRef = useRef(returnFocusRef);
  returnRef.current = returnFocusRef;

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    heading.current?.focus();

    const onKey = (e: KeyboardEvent) => {
      if (suspendRef.current) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        closeRef.current();
        return;
      }
      if (e.key !== 'Tab' || !panelRef.current) return;
      const nodes = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (nodes.length === 0) return;
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      const active = document.activeElement;
      const inside = panelRef.current.contains(active);
      if (e.shiftKey && (active === first || !inside || active === heading.current)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (active === last || !inside)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = previousOverflow;
      const target = returnRef.current?.current;
      if (target && target.isConnected) target.focus();
      else if (opener && opener !== document.body && opener.isConnected) opener.focus();
    };
    // heading is a stable ref object.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-40">
      <div
        className="absolute inset-0 bg-ink-950/60 backdrop-blur-sm"
        aria-hidden="true"
        onClick={() => {
          if (!locked) onClose();
        }}
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="absolute inset-x-0 bottom-0 mx-auto flex max-h-[88vh] w-full max-w-lg flex-col rounded-t-2xl border border-b-0 border-border bg-surface shadow-warm-lg animate-slide-up motion-reduce:animate-none"
      >
        <div className="flex items-start justify-between gap-2 px-5 pt-4">
          <h2
            id={titleId}
            ref={heading}
            tabIndex={-1}
            className="pt-2 font-display text-xl text-text-primary focus:outline-none"
          >
            {title}
          </h2>
          {!hideClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="-mr-2 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-text-secondary hover:text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 motion-reduce:transition-none"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </div>
        <div className="overflow-y-auto px-5 pb-6 pt-3">{children}</div>
      </div>
    </div>,
    document.body,
  );
}
