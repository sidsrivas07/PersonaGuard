import { Download } from 'lucide-react';
import { useApp } from '../context/AppContext';
import SeverityChart from '../components/SeverityChart';
import ExposureTrendChart from '../components/ExposureTrendChart';

export default function Reports() {
  const { exposureScore, severityCounts, trendData, remediation, findings, profile, demoMode, latestScanMetadata, connectorHealth } = useApp();
  const done = remediation.filter((a) => a.status === 'Completed').length;
  const sources = [...new Set(findings.map((f) => f.source))];
  const sourceCount = latestScanMetadata?.sources || sources.length || connectorHealth.length;
  const modeSummary = demoMode === 'cached'
    ? 'This report uses simulated cached demonstration data.'
    : demoMode === 'sandbox'
      ? 'This report summarizes findings from the local sandbox web.'
      : 'This report summarizes findings from your configured scan sources.';

  return (
    <div className="stack">
      <div className="row between wrap no-print">
        <p className="muted">A summary of your footprint report. To save as PDF, choose "Save as PDF" in the print window.</p>
        {/* window.print() opens the browser's print dialog. A print stylesheet in index.css hides the menu. */}
        <button className="btn primary" onClick={() => window.print()}><Download size={16} />Download PDF report</button>
      </div>

      <div className="card stack">
        <h2>PersonaGuard privacy report</h2>
        <p className="muted">Prepared for {profile.fullName || 'Account holder'}. {modeSummary}</p>
        <div className="grid-4">
          <div><div className="muted small">Exposure score</div><strong className="big">{exposureScore}/100</strong></div>
          <div><div className="muted small">Total findings</div><strong className="big">{findings.length}</strong></div>
          <div><div className="muted small">Sources processed</div><strong className="big">{sourceCount}</strong></div>
          <div><div className="muted small">Actions completed</div><strong className="big">{done}/{remediation.length}</strong></div>
        </div>
      </div>

      <div className="grid-2">
        <SeverityChart data={severityCounts} />
        <ExposureTrendChart data={trendData} />
      </div>

      <div className="card">
        <h3>Sources processed</h3>
        {sources.length === 0
          ? <p className="muted">No sources scanned yet.</p>
          : <ul className="plain">{sources.map((s) => <li key={s}>{s}</li>)}</ul>}
      </div>

      <div className="card">
        <h3>Recommended actions</h3>
        {remediation.length === 0
          ? <p className="muted">No remediation actions yet.</p>
          : <ul className="plain">{remediation.map((a) => <li key={a.id}>{a.status === 'Completed' ? '[done]' : '[ ]'} {a.title} ({a.priority})</li>)}</ul>}
      </div>
    </div>
  );
}
