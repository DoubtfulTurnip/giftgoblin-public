import { useEffect } from 'react';

const TAGS: Record<string, string> = {
  robots: 'noindex',
  referrer: 'no-referrer',
};

export function useSantaPageMeta(): void {
  useEffect(() => {
    const restore: Array<() => void> = [];
    Object.entries(TAGS).forEach(([name, content]) => {
      const existing = document.head.querySelector<HTMLMetaElement>(`meta[name="${name}"]`);
      if (existing) {
        const previous = existing.getAttribute('content');
        existing.setAttribute('content', content);
        restore.push(() => {
          if (previous === null) existing.removeAttribute('content');
          else existing.setAttribute('content', previous);
        });
      } else {
        const meta = document.createElement('meta');
        meta.name = name;
        meta.content = content;
        document.head.appendChild(meta);
        restore.push(() => meta.remove());
      }
    });
    return () => restore.forEach((fn) => fn());
  }, []);
}
