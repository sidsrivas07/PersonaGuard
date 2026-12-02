import { ArrowRight } from 'lucide-react';

export default function ScanSequence({ scanState, onDismiss, onViewFindings }) {
  if (scanState.status === 'ready') return null;
  const details = scanState.sourceDetails || [];
  const total = details.reduce((sum, source) => sum + (source.findings || 0), 0);
  return <div className="card stack" role="region" aria-live="polite" aria-label="Scan sequence">
    <div className="row between wrap"><div>
      <h4>{scanState.status === 'scanning' ? 'Scanning your sources…' : scanState.status === 'completed' ? 'Scan completed' : 'Scan could not complete'}</h4>
      {scanState.status === 'completed' && <p className="muted small">{details.length} sources · {total} results reviewed</p>}
      {scanState.error && <p className="notice warn">{scanState.error}</p>}
    </div><div className="row gap">
      {scanState.status === 'completed' && <button className="btn btn-sm primary" onClick={onViewFindings}>View findings <ArrowRight size={13} /></button>}
      {scanState.status !== 'scanning' && <button className="btn btn-sm" onClick={onDismiss}>Dismiss</button>}
    </div></div>
    {details.length > 0 && <ul className="scan-source-list" role="list">{details.map((source) => <li className="scan-source-item" key={source.id}>
      <span>{source.name}</span><span className="muted small">{source.status} · {source.findings} finding{source.findings === 1 ? '' : 's'}
        {source.error && ` · ${source.error}`}{source.quotaReached && source.cached && ' · quota reached, cached results'}</span>
    </li>)}</ul>}
  </div>;
}
