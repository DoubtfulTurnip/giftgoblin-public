import React, { useId } from 'react';
import { clsx } from 'clsx';

interface TooltipProps {
  text: string | null;
  children: (describedBy: string | undefined) => React.ReactNode;
  className?: string;
}

export function Tooltip({ text, children, className }: TooltipProps) {
  const id = useId();
  if (!text) return <div className={className}>{children(undefined)}</div>;

  return (
    <div className={clsx('relative group', className)} tabIndex={0} aria-describedby={id}>
      {children(id)}
      <span
        id={id}
        role="tooltip"
        className={clsx(
          'pointer-events-none absolute left-0 bottom-full z-20 mb-1 w-max max-w-xs rounded-md',
          'bg-gray-900 px-2.5 py-1.5 text-xs leading-snug text-white shadow-lg',
          'opacity-0 transition-opacity duration-150',
          'group-hover:opacity-100 group-focus:opacity-100 group-focus-within:opacity-100'
        )}
      >
        {text}
      </span>
    </div>
  );
}
