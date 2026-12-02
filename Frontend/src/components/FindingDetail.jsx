import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import StatusBadge from './StatusBadge';
import { useApp } from '../context/AppContext';
import { apiFetch as fetch } from '../services/api';

// Slide-over panel with the full detail of one finding. Reads the live finding from context
// so a status change updates the exposure score and dashboard immediately.
export default function FindingDetail({ findingId, onClose }) {
  const { findings, setFindingStatus, confirmFinding, overrideClassification, refreshRemediation, demoMode } = useApp();
  const f = findings.find((x) => x.id === findingId);
  const [recipient, setRecipient] = useState('');
  const [draft, setDraft] = useState(null);
  const [message, setMessage] = useState('');

  const createDraft = async () => {
    try {
      const res = await fetch(`/api/findings/${f.id}/takedown-draft`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ recipient }),
      });
      const data = await res.json();
      if (!res.ok) { setMessage(data.detail || 'Could not create draft.'); return; }
      setDraft(data);
      setMessage('Draft ready. Review it before sending.');
    } catch { setMessage('Backend unavailable. Could not create draft.'); }
  };

  const sendToOutbox = async () => {
    try {
      const res = await fetch('/api/outbox', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ recipient, subject: draft.subject, body: draft.body, findingId: f.id }),
      });
      setMessage(res.ok ? 'Saved to Demo Outbox.' : 'Could not save to Demo Outbox.');
    } catch { setMessage('Backend unavailable. Could not save to Demo Outbox.'); }
  };

  const markRequested = async () => {
    try {
      const res = await fetch('/api/remediation/request-takedown', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ recipient, subject: draft.subject, body: draft.body, findingId: f.id }),
      });
      if (res.ok) await refreshRemediation();
      setMessage(res.ok ? 'Request marked; follow up in 14 days.' : 'Could not mark request.');
    } catch { setMessage('Backend unavailable. Could not mark request.'); }
  };

  // Close on Escape key
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!f) return null;

  return (
    <div className="overlay" onClick={onClose} role="presentation">
      <aside
        className="drawer"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={`Details for: ${f.title}`}
      >
        <button className="icon-btn drawer-close" onClick={onClose} aria-label="Close finding details">
          <X size={18} />
        </button>
        <div className="row gap">
          <StatusBadge value={f.severity} />
          <StatusBadge value={f.status} />
        </div>
        <h2>{f.title}</h2>
        <dl className="details">
          <dt>Source</dt>
          <dd>{f.source}</dd>
          <dt>Category</dt>
          <dd>{f.category}</dd>
          {f.maskedValue && (
            <>
              <dt>Exposed value</dt>
              <dd><code className="masked-val tabular">{f.maskedValue}</code></dd>
            </>
          )}
          <dt>Date discovered</dt>
          <dd className="tabular">{f.dateFound}</dd>
          <dt>Confidence</dt>
          <dd className="tabular">{f.confidence}%{(f.isCached || demoMode === 'cached') ? ' (simulated)' : ''}</dd>
          <dt>Recommended action</dt>
          <dd>{f.recommendedAction}</dd>
        </dl>
        {f.status === 'needs_confirmation' && (
          <div className="stack"><strong>Is this you?</strong><div className="row gap wrap">
            <button className="btn" onClick={() => confirmFinding(f.id, 'yes')}>Yes</button>
            <button className="btn" onClick={() => confirmFinding(f.id, 'no')}>No</button>
            <button className="btn" onClick={() => confirmFinding(f.id, 'not_sure')}>Not sure</button>
          </div></div>
        )}
        {f.classificationReason && <p className="muted small">Classification: {f.classificationReason}{f.classificationConfidence != null && ` (${f.classificationConfidence}% confidence)`}</p>}
        <label className="field"><span>Severity</span><select value={f.severity} onChange={(e) => overrideClassification(f.id, e.target.value)}>
          {['Low', 'Medium', 'High', 'Critical'].map((level) => <option key={level}>{level}</option>)}
        </select></label>
        {f.status !== 'needs_confirmation' && <label className="field">
          <span>Remediation status</span>
          <select
            value={f.status}
            onChange={(e) => setFindingStatus(f.id, e.target.value)}
            aria-label="Change remediation status"
          >
            <option>Open</option>
            <option>Reviewing</option>
            <option>Resolved</option>
          </select>
        </label>}
        <p className="muted small">
          Marking as Resolved removes this item from your exposure calculation and recalculates your score in real time.
        </p>
        {f.url && <div className="stack"><h3>Removal request</h3>
          <label className="field"><span>Recipient email (you choose)</span><input type="email" value={recipient} onChange={(e) => setRecipient(e.target.value)} /></label>
          <button className="btn" disabled={!recipient} onClick={createDraft}>Create takedown draft</button>
          {draft && <><label className="field"><span>Subject</span><input value={draft.subject} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} /></label>
            <label className="field"><span>Message</span><textarea rows={10} value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} /></label>
            <div className="row gap wrap">
              <button className="btn" onClick={() => navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`).catch(() => setMessage('Clipboard unavailable.'))}>Copy</button>
              <a className="btn" href={`mailto:${encodeURIComponent(recipient)}?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`}>Open in email app</a>
              {demoMode !== 'live' && <button className="btn" onClick={sendToOutbox}>Send to Demo Outbox</button>}
              <button className="btn" onClick={markRequested}>Mark as requested</button>
            </div></>}
          {message && <p role="status">{message}</p>}
        </div>}
      </aside>
    </div>
  );
}
