import { useEffect, useState } from 'react';
import { apiFetch as fetch } from '../services/api';

export default function Outbox() {
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    fetch('/api/outbox').then((r) => { if (!r.ok) throw new Error('Could not load Demo Outbox. Check the mode and backend.'); return r.json(); })
      .then(setMessages).catch((err) => setError(err.message)).finally(() => setLoading(false));
  }, []);
  return <div className="stack"><h2>Demo Outbox</h2><p className="muted">Messages here are simulated and were not emailed.</p>
    {loading && <p role="status">Loading outbox…</p>}
    {error && <div className="notice warn">{error}</div>}
    {!loading && !error && messages.length === 0 && <p>No messages yet.</p>}
    {messages.map((m) => <div className="card stack" key={m.id}><strong>{m.subject}</strong><p>To: {m.recipient}</p><pre className="template">{m.body}</pre></div>)}
  </div>;
}
