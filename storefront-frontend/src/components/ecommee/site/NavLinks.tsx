'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

/** The header's page links, marking the page you are on. */
export default function NavLinks({ links, className }: Readonly<{ links: readonly { href: string; label: string }[]; className?: string }>) {
  const path = usePathname();
  return (
    <nav className={className} aria-label="Main">
      {links.map(link => (
        <Link key={link.href} href={link.href} aria-current={path === link.href ? 'page' : undefined}>
          {link.label}
        </Link>
      ))}
    </nav>
  );
}
