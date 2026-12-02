import { useState, useEffect } from 'react';
import { Play, CheckCircle2, AlertTriangle, ScanFace, Sliders, RefreshCw } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { fetchImageMatches } from '../services/scanService';
import { apiFetch } from '../services/api';
import StatusBadge from '../components/StatusBadge';
import DemoNotice from '../components/DemoNotice';
import ScanSequence from '../components/ScanSequence';

function CandidateImage({ url, alt }) {
  const [blobUrl, setBlobUrl] = useState('');
  useEffect(() => {
    let active = true;
    let objectUrl = '';
    apiFetch(url).then(response => {
      if (!response.ok) throw new Error('Preview unavailable');
      return response.blob();
    }).then(blob => {
      objectUrl = URL.createObjectURL(blob);
      if (active) setBlobUrl(objectUrl);
      else URL.revokeObjectURL(objectUrl);
    }).catch(() => {});
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [url]);
  return blobUrl ? <img className="match-thumb" src={blobUrl} alt={alt} /> : <div className="match-thumb">Preview unavailable</div>;
}

export default function Scans() {
  const { scans, scanState, runScan, profile, referencePhoto, setPage, setScanState, confirmFinding, findings } = useApp();
  const [deferredIds, setDeferredIds] = useState({});

  const reviewStatusFor = (m) => {
    if (!m.finding_id) return null;
    const found = findings.find((f) => f.id === m.finding_id);
    if (found?.status === 'Open') return 'Confirmed';
    if (found?.status === 'Resolved') return 'Rejected';
    if (deferredIds[m.finding_id]) return 'Needs review';
    return null;
  };
  
  // Face-matching state
  const [matchData, setMatchData] = useState({
    isLive: false,
    threshold: 0.45,
    matches: [],
  });
  const [threshold, setThreshold] = useState(0.45);
  const [matchingLoading, setMatchingLoading] = useState(false);

  const scanning = scanState.status === 'scanning';
  const canScan = profile.consentGiven && !scanning;

  const runFaceMatch = async () => {
    setMatchingLoading(true);
    try {
      const res = await fetchImageMatches({
        threshold,
        referenceFile: referencePhoto?.file || null,
        consentGiven: Boolean(referencePhoto?.file && profile.consentGiven),
      });
      setMatchData(res);
    } catch (err) {
      console.error('Face match failed:', err);
    } finally {
      setMatchingLoading(false);
    }
  };

  useEffect(() => {
    if (referencePhoto?.file && profile.consentGiven) runFaceMatch();
  }, [referencePhoto]);

  return (
    <div className="stack">
      <DemoNotice>Scan sources depend on the selected mode. Cached results are labeled in the scan history.</DemoNotice>

      <div className="card stack">
        <div className="row between wrap">
          <div className="row gap">
            <h3>Scan status</h3>
            <StatusBadge value={scanState.status === 'ready' ? 'Ready' : scanState.status === 'scanning' ? 'Scanning' : scanState.status === 'completed' ? 'Completed' : 'Failed'} />
          </div>
          <button className="btn primary" disabled={!canScan} onClick={() => runScan()}>
            <Play size={16} />
            {scanning ? 'Audit running...' : 'Start demonstration scan'}
          </button>
        </div>

        {!profile.consentGiven && (
          <div className="notice warn">Consent is needed before a scan. <button className="link" onClick={() => setPage('identity')}>Open My Identity</button></div>
        )}

        {/* 6-Source Scan Sequence */}
        <ScanSequence
          scanState={scanState}
          onDismiss={() => setScanState({ status: 'ready', progress: 0, currentSource: '', completedIndex: 0, error: '' })}
          onViewFindings={() => setPage('findings')}
        />
      </div>

      <div className="card">
        <h3>Scan history</h3>
        {scans.length === 0 && <p className="muted">No scans yet. Give consent, then start a scan.</p>}
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Scan</th><th>Date</th><th>Status</th><th>Findings</th><th>Sources processed</th></tr></thead>
            <tbody>
              {scans.map((s) => (
                <tr key={s.id + s.date}>
                  <td>{s.id}</td><td className="muted">{s.date}</td>
                  <td><StatusBadge value={s.status} />{s.error && <div className="muted small">{s.error}</div>}</td>
                  <td>{s.findings}</td><td>{s.sources}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Face Matching Module Section */}
      <div className="card stack">
        <div className="row between wrap">
          <div className="row gap">
            <ScanFace size={20} style={{ color: 'var(--accent)' }} />
            <h3>Image Matching & Face Tracking</h3>
            {matchData.isLive ? (
              <span className="badge badge-confirmed">InsightFace Engine Live</span>
            ) : (
              <span className="badge badge-medium">Local matching unavailable</span>
            )}
          </div>
          <div className="row gap">
            <div className="row gap" style={{ fontSize: '13px', color: 'var(--muted)' }}>
              <Sliders size={14} />
              <span>Threshold: <strong>{threshold}</strong></span>
              <input
                type="range"
                aria-label="Face similarity threshold"
                min="0.25"
                max="0.75"
                step="0.05"
                value={threshold}
                onChange={(e) => setThreshold(parseFloat(e.target.value))}
                style={{ width: '90px', accentColor: 'var(--accent)' }}
              />
            </div>
            <button
              className="btn"
              onClick={runFaceMatch}
              disabled={matchingLoading || !referencePhoto?.file || !profile.consentGiven}
            >
              <RefreshCw size={14} className={matchingLoading ? 'spin' : ''} />
              {matchingLoading ? 'Matching…' : 'Re-run Matching'}
            </button>
          </div>
        </div>

        {matchData.isLive ? (
          <div className="notice success">
            Connected to <strong>InsightFace (buffalo_l)</strong> on CPU. Scored against {matchData.totalCandidates || matchData.matches?.length} candidate image(s) with {matchData.positiveMatches || 0} match(es) above {threshold} similarity threshold.
          </div>
        ) : (
          <div className="notice warn">
            {matchData.error || 'Upload your own photo to run local matching.'}
          </div>
        )}

        {!referencePhoto && (
          <p className="muted small">
            Upload your own reference photo and give biometric consent in <button className="link" onClick={() => setPage('identity')}>My Identity</button> before matching.
          </p>
        )}

        <div className="stack" style={{ gap: '12px' }}>
          {matchData.matches.map((m) => (
            <div key={m.id} className={`match-card ${m.is_match ? 'is-match' : ''}`}>
              {referencePhoto?.url && <img className="match-thumb" src={referencePhoto.url} alt="Your reference" />}
              {m.image_url ? (
                <CandidateImage url={m.image_url} alt={m.filename} />
              ) : (
                <div className="match-thumb" style={{ display: 'grid', placeItems: 'center', background: 'var(--surface-3)', fontSize: '12px', color: 'var(--muted)' }}>
                  Preview
                </div>
              )}
              <div className="stack grow" style={{ gap: '4px' }}>
                <div className="row between wrap">
                  <div style={{ fontWeight: 600 }}>{m.filename || m.reference}</div>
                  <div className="row gap">
                    <span className="muted small">{m.source}</span>
                    {m.is_match ? (
                      <span className="badge badge-high">Match Found</span>
                    ) : (
                      <span className="badge badge-open">No Match</span>
                    )}
                  </div>
                </div>

                <div className="row gap wrap" style={{ fontSize: '13px' }}>
                  <div className="row gap" style={{ minWidth: '150px' }}>
                    <span className="muted">Similarity:</span>
                    <strong style={{ color: m.is_match ? 'var(--high)' : 'var(--text)' }}>
                      {m.similarity}%
                    </strong>
                    <div className="progress" style={{ width: '60px', height: '6px' }}>
                      <div
                        className="progress-bar"
                        style={{
                          width: `${Math.min(100, m.similarity)}%`,
                          background: m.is_match ? 'var(--high)' : 'var(--muted)',
                        }}
                      />
                    </div>
                  </div>
                  {m.num_faces_detected !== undefined && (
                    <span className="muted">· {m.num_faces_detected} face(s) evaluated</span>
                  )}
                  {m.assessment && (
                    <span className="muted">· {m.assessment}</span>
                  )}
                </div>
              </div>

              <div>
                {(() => {
                  const review = reviewStatusFor(m);
                  if (review && review !== 'Needs review') {
                    return <StatusBadge value={review} />;
                  }
                  return (
                    <div className="row gap">
                      {review === 'Needs review' && <span className="muted small">Still awaiting confirmation.</span>}
                      <button className="btn small" disabled={!m.finding_id} onClick={() => confirmFinding(m.finding_id, 'yes')}>
                        Confirm
                      </button>
                      <button className="btn small" disabled={!m.finding_id} onClick={() => confirmFinding(m.finding_id, 'no')}>
                        Reject
                      </button>
                      <button className="btn small" disabled={!m.finding_id} onClick={async () => { if (await confirmFinding(m.finding_id, 'not_sure')) setDeferredIds((d) => ({ ...d, [m.finding_id]: true })); }}>
                        Not sure
                      </button>
                    </div>
                  );
                })()}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
