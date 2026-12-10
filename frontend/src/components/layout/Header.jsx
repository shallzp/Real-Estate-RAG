'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

const links = [
  { href: '/assistant', label: 'Chat' },
  { href: '/properties', label: 'Properties' },
  { href: '/knowledge-base', label: 'Documents' },
];

export default function Header() {
  const pathname = usePathname();

  return (
    <header className="app-header">
      <Link className="brand" href="/assistant" aria-label="Real Estate Assistant home">
        <span className="brand-mark" aria-hidden="true">✦</span>
        <span>Estate<span className="brand-accent">wise</span></span>
      </Link>
      <nav className="top-navigation" aria-label="Main navigation">
        {links.map(({ href, label }) => (
          <Link
            key={label}
            className={pathname === href ? 'active' : undefined}
            href={href}
          >
            {label}
          </Link>
        ))}
      </nav>
      <div className="user-profile">
        <span>Workspace</span>
        <span className="user-avatar" aria-hidden="true">E</span>
      </div>
    </header>
  );
}
