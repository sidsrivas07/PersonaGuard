import { lazy, Suspense, useState } from 'react';
import { AppProvider, useApp } from './context/AppContext';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Login from './pages/Login';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const Identity = lazy(() => import('./pages/Identity'));
const Scans = lazy(() => import('./pages/Scans'));
const Findings = lazy(() => import('./pages/Findings'));
const Remediation = lazy(() => import('./pages/Remediation'));
const Alerts = lazy(() => import('./pages/Alerts'));
const Reports = lazy(() => import('./pages/Reports'));
const Settings = lazy(() => import('./pages/Settings'));
const Outbox = lazy(() => import('./pages/Outbox'));

// NAVIGATION: no router library. `page` (from context) is a string such as 'findings'.
// This map turns that string into the page component to show.
const PAGES = {
  dashboard: { title: 'Dashboard', component: Dashboard },
  identity: { title: 'My Identity', component: Identity },
  scans: { title: 'Scans', component: Scans },
  findings: { title: 'Findings', component: Findings },
  remediation: { title: 'Remediation', component: Remediation },
  alerts: { title: 'Alerts', component: Alerts },
  reports: { title: 'Reports', component: Reports },
  settings: { title: 'Settings', component: Settings },
  outbox: { title: 'Demo Outbox', component: Outbox },
};

function Layout() {
  const { page, setPage, authenticated, login, logout, backendLoading, backendError } = useApp();
  const [menuOpen, setMenuOpen] = useState(false); // mobile drawer
  if (!authenticated) return <Login onAuthenticated={login} />;
  const { title, component: Page } = PAGES[page] || PAGES.dashboard;

  const go = (key) => { setPage(key); setMenuOpen(false); window.scrollTo(0, 0); };

  return (
    <div className="app">
      <Sidebar open={menuOpen} onNavigate={go} />
      {menuOpen && <div className="scrim" onClick={() => setMenuOpen(false)} />}
      <div className="main">
        <Header title={title} onMenu={() => setMenuOpen(true)} />
        <button className="btn" style={{ alignSelf: 'flex-end', margin: 12 }} onClick={logout}>Log out</button>
        <main className="content">
          {backendLoading && <div className="notice" role="status">Loading account data…</div>}
          {backendError && <div className="notice warn" role="alert">{backendError}</div>}
          {!backendLoading && <Suspense fallback={<div className="notice">Loading page…</div>}><Page /></Suspense>}
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return <AppProvider><Layout /></AppProvider>;
}
