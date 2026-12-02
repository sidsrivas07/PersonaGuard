import { useState } from 'react';
import { Server, ShieldCheck, Zap } from 'lucide-react';
import { useApp } from '../context/AppContext';
import ThemeToggle from '../components/ThemeToggle';
import { apiFetch as fetch } from '../services/api';

export default function Settings() {
  const { settings, setSettings, logout, demoMode, setDemoMode, connectorHealth } = useApp();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [auditEntries, setAuditEntries] = useState([]);
  const [deleteMessage, setDeleteMessage] = useState('');

  const deleteData = async () => {
    const res = await fetch('/api/user/data/delete', { method: 'POST' });
    if (!res.ok) { setDeleteMessage('Could not delete server data.'); return; }
    Object.keys(localStorage).filter((key) => key.startsWith('pg_')).forEach((key) => localStorage.removeItem(key));
    localStorage.setItem('pg_deleted', 'true');
    setDeleteMessage('Data deleted. Register a new account to continue.');
    setConfirmDelete(false);
    logout();
  };

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row between wrap">
          <div className="row gap">
            <Zap size={18} style={{ color: 'var(--accent)' }} />
            <h3>Demo & Connector Mode</h3>
          </div>
          <span className="badge badge-confirmed" style={{ textTransform: 'uppercase' }}>
            Current: {demoMode}
          </span>
        </div>
        <p className="muted small">
          Control how connectors execute audit scans during live lab demonstrations.
        </p>

        <div className="grid-2" style={{ gap: '12px' }}>
          {[
            {
              id: 'sandbox',
              title: 'Sandbox web',
              desc: 'Scan only the local fake web at localhost:9000. Failed sources show their reason.',
            },
            {
              id: 'hybrid',
              title: 'Hybrid (Recommended)',
              desc: 'Executes real live connectors where API keys exist in .env; automatically falls back to curated cached data if a source is unavailable or rate-limited.',
            },
            {
              id: 'live',
              title: 'Live Only',
              desc: 'Strictly queries live third-party APIs. Sources without valid credentials will be skipped gracefully with explicit reason.',
            },
            {
              id: 'cached',
              title: 'Cached Only (Offline)',
              desc: '100% offline capability. Uses curated seed data ensuring the lab demo never fails even without Wi-Fi or API keys.',
            },
          ].map((modeOption) => (
            <label
              key={modeOption.id}
              className={`card ${demoMode === modeOption.id ? 'is-selected' : ''}`}
              style={{
                cursor: 'pointer',
                border: demoMode === modeOption.id ? '2px solid var(--accent)' : '1px solid var(--border)',
                background: demoMode === modeOption.id ? 'var(--surface-2)' : 'var(--surface)',
                padding: '14px',
              }}
            >
              <div className="row gap" style={{ alignItems: 'flex-start' }}>
                <input
                  type="radio"
                  name="demoMode"
                  value={modeOption.id}
                  checked={demoMode === modeOption.id}
                  onChange={() => setDemoMode(modeOption.id)}
                  style={{ marginTop: '3px' }}
                />
                <div>
                  <strong>{modeOption.title}</strong>
                  <p className="muted small" style={{ marginTop: '4px' }}>
                    {modeOption.desc}
                  </p>
                </div>
              </div>
            </label>
          ))}
        </div>

        {connectorHealth && connectorHealth.length > 0 && (
          <div className="stack" style={{ marginTop: '8px' }}>
            <h4>Connector Availability Status</h4>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Connector</th>
                    <th>Available</th>
                    <th>Effective Mode</th>
                  </tr>
                </thead>
                <tbody>
                  {connectorHealth.map((c) => (
                    <tr key={c.id}>
                      <td><strong>{c.name}</strong></td>
                      <td>
                        <span className={`badge ${c.available ? 'badge-resolved' : 'badge-open'}`}>
                          {c.available ? 'Yes' : 'No'}
                        </span>
                      </td>
                      <td>
                        <span className="badge badge-low" style={{ textTransform: 'capitalize' }}>
                          {c.effective}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        {connectorHealth.length === 0 && <p className="muted">Connector status unavailable. Check the backend.</p>}
      </div>

      <div className="card stack">
        <h3>Appearance</h3>
        <ThemeToggle showLabels />
        <p className="muted small">System follows your laptop or phone setting and switches with it. Your choice is saved in this browser.</p>
      </div>

      <div className="card stack">
        <h3>Preferences</h3>
        <label className="check"><input type="checkbox" checked={settings.emailAlerts} onChange={(e) => setSettings({ ...settings, emailAlerts: e.target.checked })} />E-mail me about new exposure (preference only; no e-mails are sent in this demo)</label>
        <label className="field narrow"><span>Re-scan reminder</span>
          <select value={settings.scanReminder} onChange={(e) => setSettings({ ...settings, scanReminder: e.target.value })}>
            <option>Weekly</option><option>Every 2 weeks</option><option>Monthly</option><option>Off</option>
          </select>
        </label>
      </div>

      <div className="card stack">
        <h3>Consent and privacy</h3>
        <p>PersonaGuard is designed for self-audit. You should only enter your own details, and scans should only use sources that permit access.</p>
        <p className="muted">Consent changes are recorded by the local backend.</p>
      </div>

      <div className="card stack">
        <h3>Data retention</h3>
        <p>Profile and findings are stored in the local backend database. The reference photo is held in browser memory for the session.</p>
        {deleteMessage && <p role="status">{deleteMessage}</p>}
        {!confirmDelete ? <button className="btn" onClick={() => setConfirmDelete(true)}>Delete my data</button>
          : <div className="row gap wrap"><span>Delete your local profile, findings, scans, drafts and outbox?</span>
            <button className="btn primary" onClick={deleteData}>Yes, delete my data</button>
            <button className="btn" onClick={() => setConfirmDelete(false)}>Cancel</button></div>}
      </div>

      <div className="card stack">
        <h3>Audit log</h3>
        <button className="btn" onClick={async () => {
          try {
            const r = await fetch('/api/audit-log');
            if (!r.ok) throw new Error('Could not load audit log.');
            setAuditEntries(await r.json());
          } catch (err) {
            setDeleteMessage(err.message || 'Could not load audit log.');
          }
        }}>Load audit log</button>
        {auditEntries.length === 0
          ? <p className="muted small">No audit entries loaded yet.</p>
          : <ul>{auditEntries.map((entry) => <li key={entry.id}>{entry.timestamp} · {entry.action} {entry.source || ''}</li>)}</ul>}
      </div>

      <div className="card stack">
        <h3>Reset demonstration data</h3>
        <p className="muted">From the project directory, run <code>python -m backend.seed_team --reset</code> to restore the three fake demo accounts to the cached 68 / 27 baseline.</p>
      </div>
    </div>
  );
}
