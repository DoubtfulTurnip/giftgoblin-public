import { useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import { Gift } from 'lucide-react';
import { Card, CardContent } from '../ui';

export function SantaShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-surface text-text-primary flex flex-col">
      <main className="flex-1 w-full max-w-xl mx-auto px-4 pt-6 pb-8 space-y-5">
        <div className="flex items-center gap-2 text-sm text-text-secondary">
          <Gift className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
          <span className="font-display">GiftGoblin Secret Santa</span>
        </div>
        {children}
      </main>
    </div>
  );
}

export function SantaMessage({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <Card>
      <CardContent className="space-y-4">
        <h1 ref={ref} tabIndex={-1} className="font-display text-2xl text-text-primary focus:outline-none">
          {title}
        </h1>
        {children && <div className="space-y-3 text-base text-text-secondary">{children}</div>}
        {action}
      </CardContent>
    </Card>
  );
}
