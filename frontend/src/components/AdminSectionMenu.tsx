import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';

export interface SectionGroup<T extends string> {
  group: string;
  tabs: { id: T; label: string }[];
}

interface Props<T extends string> {
  sections: SectionGroup<T>[];
  active: T;
  onSelect: (id: T) => void;
}

export function AdminSectionMenu<T extends string>({ sections, active, onSelect }: Props<T>) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const label = sections.flatMap(section => section.tabs).find(tab => tab.id === active)?.label ?? '';

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false); };
    const outside = (event: MouseEvent | TouchEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('keydown', close);
    document.addEventListener('mousedown', outside);
    document.addEventListener('touchstart', outside);
    return () => {
      document.removeEventListener('keydown', close);
      document.removeEventListener('mousedown', outside);
      document.removeEventListener('touchstart', outside);
    };
  }, [open]);

  return (
    <div ref={root} className="sm:hidden">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="admin-section-list"
        onClick={() => setOpen(value => !value)}
        className="flex min-h-[48px] w-full items-center justify-between gap-2 rounded-xl border border-border bg-surface-raised px-4 text-left text-base font-medium text-text-primary"
      >
        <span className="min-w-0 truncate">{label}</span>
        <ChevronDown className={`h-5 w-5 shrink-0 text-text-secondary transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {open && (
        <div
          id="admin-section-list"
          className="mt-2 max-h-[60vh] overflow-y-auto overscroll-contain rounded-xl border border-border bg-surface-raised p-2"
        >
          {sections.map(({ group, tabs }) => (
            <div key={group} className="py-1">
              <p className="px-3 pb-1 pt-2 text-xs font-semibold uppercase tracking-wide text-text-secondary">{group}</p>
              {tabs.map(tab => (
                <button
                  key={tab.id}
                  type="button"
                  aria-current={active === tab.id ? 'page' : undefined}
                  onClick={() => { onSelect(tab.id); setOpen(false); }}
                  className={`flex min-h-[44px] w-full items-center justify-between gap-2 rounded-lg px-3 text-left text-sm ${
                    active === tab.id ? 'bg-goblin-700 text-white' : 'text-text-primary hover:bg-surface-overlay'
                  }`}
                >
                  <span>{tab.label}</span>
                  {active === tab.id && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
