'use client';

import { usePathname } from 'next/navigation';
import { useEffect, useRef, type ReactNode } from 'react';

/**
 * The phone menu. A plain <details> stays open after a link is tapped (the page
 * changes without a reload), so close it on a tap inside or outside, on Escape,
 * and whenever the page changes.
 */
export default function MobileMenu({ className, summary, children }: Readonly<{ className?: string; summary: ReactNode; children: ReactNode }>) {
  const ref = useRef<HTMLDetailsElement>(null);
  const path = usePathname();

  useEffect(() => {
    if (ref.current) ref.current.open = false;
  }, [path]);

  useEffect(() => {
    const close = () => {
      if (ref.current) ref.current.open = false;
    };
    const onPointer = (e: PointerEvent) => {
      const menu = ref.current;
      if (!menu?.open) return;
      const target = e.target as Node;
      // A tap outside closes it (links inside close it on click; the summary toggles itself).
      if (!menu.contains(target)) close();
    };
    const onClick = (e: MouseEvent) => {
      if ((e.target as Element).closest?.('a')) close();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && ref.current?.open) {
        close();
        ref.current.querySelector('summary')?.focus();
      }
    };
    const menu = ref.current;
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    menu?.addEventListener('click', onClick);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
      menu?.removeEventListener('click', onClick);
    };
  }, []);

  return (
    <details ref={ref} className={className}>
      {summary}
      {children}
    </details>
  );
}
