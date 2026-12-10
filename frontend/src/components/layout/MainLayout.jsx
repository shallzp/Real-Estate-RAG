import Header from './Header.jsx';
import Sidebar from './Sidebar.jsx';

export default function MainLayout({ children }) {
  return (
    <div className="app-shell">
      <Header />
      <div className="app-body">
        <Sidebar />
        <main className="main-content">{children}</main>
      </div>
    </div>
  );
}
