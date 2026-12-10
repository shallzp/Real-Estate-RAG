'use client';

import { usePathname } from 'next/navigation';
import Header from './Header.jsx';
import Sidebar from './Sidebar.jsx';

export default function MainLayout({ children }) {
  const pathname = usePathname();
  const showSidebar = pathname === '/assistant';

  return (
    <div className="app-shell">
      <Header />
      <div className={`app-body${showSidebar ? '' : ' app-body-no-sidebar'}`}>
        {showSidebar && <Sidebar />}
        <main className="main-content">{children}</main>
      </div>
    </div>
  );
}
