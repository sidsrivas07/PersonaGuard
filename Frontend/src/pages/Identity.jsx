import { useState } from 'react';
import { Upload, Trash2, Pencil, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { detectFace } from '../services/scanService';
import DemoNotice from '../components/DemoNotice';

const HANDLES = [['linkedin', 'LinkedIn'], ['github', 'GitHub'], ['instagram', 'Instagram'], ['x', 'X']];

export default function Identity() {
  const { profile, setProfile, referencePhoto, setReferencePhoto, runScan, setPage, demoMode } = useApp();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(profile); // edit a copy; only "Save" writes to the real profile
  const [saved, setSaved] = useState(false);
  const [detecting, setDetecting] = useState(false);
  const [detectionError, setDetectionError] = useState(null);
  const [biometricConsent, setBiometricConsent] = useState(false);
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState('');

  const change = (field, value) => setDraft((d) => ({ ...d, [field]: value }));
  const changeHandle = (key, value) => setDraft((d) => ({ ...d, handles: { ...d.handles, [key]: value } }));

  const save = async (e) => {
    e.preventDefault();
    setSaving(true); setProfileError('');
    try {
      await setProfile(draft); setEditing(false); setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err) { setProfileError(err.message); }
    finally { setSaving(false); }
  };

  // Run real face detection with the InsightFace AI backend
  const onPhoto = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !biometricConsent) return;

    setDetecting(true);
    setDetectionError(null);
    const localUrl = URL.createObjectURL(file);

    try {
      const result = await detectFace(file, biometricConsent);
      if (!result.face_detected) {
        URL.revokeObjectURL(localUrl);
        setDetectionError(result.message || 'No face detected. Choose a clear portrait.');
        return;
      }
      setReferencePhoto({
        url: localUrl,
        name: file.name,
        file: file,
        detection: result,
      });
    } catch (err) {
      URL.revokeObjectURL(localUrl);
      setDetectionError(err.message || 'Face detection unavailable.');
    } finally {
      setDetecting(false);
    }
  };

  const toggleConsent = async () => {
    const consentGiven = !profile.consentGiven;
    setProfileError('');
    try { await setProfile({ ...profile, consentGiven, consentDate: consentGiven ? new Date().toISOString().slice(0, 10) : profile.consentDate }); }
    catch (err) { setProfileError(err.message); }
  };

  return (
    <div className="stack">
      <DemoNotice>This profile is stored in your local account. Sandbox personas are invented; real scans are for self-audit.</DemoNotice>
      {demoMode === 'sandbox' && <p className="muted small">For the local face fixture, the user-provided reference is at <code>sandbox/gallery/reference.jpg</code>. Upload it only if you have permission to use it.</p>}
      {saved && <div className="notice success">Profile saved to the local backend.</div>}
      {profileError && <div className="notice warn" role="alert">{profileError}</div>}

      <form className="card stack" onSubmit={save}>
        <div className="row between">
          <h3>Identity details</h3>
          {!editing
            ? <button type="button" className="btn" onClick={() => { setDraft(profile); setEditing(true); }}><Pencil size={14} />Edit</button>
            : <div className="row gap"><button type="button" className="btn" onClick={() => setEditing(false)}>Cancel</button><button className="btn primary" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button></div>}
        </div>
        <div className="grid-2">
          <label className="field"><span>Full name</span><input disabled={!editing} required value={editing ? draft.fullName : profile.fullName} onChange={(e) => change('fullName', e.target.value)} /></label>
          <label className="field"><span>Account email</span><input type="email" disabled required value={profile.email} /></label>
          <label className="field"><span>Phone number</span><input disabled={!editing} value={editing ? draft.phone : profile.phone} onChange={(e) => change('phone', e.target.value)} /></label>
        </div>
        <h4>Social-media handles</h4>
        <div className="grid-2">
          {HANDLES.map(([key, label]) => (
            <label className="field" key={key}><span>{label}</span>
              <input disabled={!editing} value={(editing ? draft.handles?.[key] : profile.handles?.[key]) || ''} onChange={(e) => changeHandle(key, e.target.value)} />
            </label>
          ))}
        </div>
      </form>

      <div className="grid-2">
        <div className="card stack">
          <div className="row between">
            <h3>Reference photo (Face-Matching)</h3>
            <span className="pill">InsightFace ArcFace</span>
          </div>
          <p className="muted small">
            Processed with InsightFace on Apple Silicon CPU. Used exclusively to detect matching faces during scans. Raw facial embeddings are never permanently stored.
          </p>

          {detecting && (
            <div className="notice warn">
              <Loader2 size={16} className="spin" /> Analyzing facial geometry & landmarks…
            </div>
          )}

          {detectionError && (
            <div className="notice warn">
              <AlertCircle size={16} /> {detectionError}
            </div>
          )}

          <label className="check"><input type="checkbox" checked={biometricConsent} onChange={(e) => setBiometricConsent(e.target.checked)} />I have permission to use this photo and consent to local face processing for this session.</label>
          {referencePhoto ? (
            <div className="stack">
              <div className="row gap" style={{ alignItems: 'flex-start' }}>
                <div className="face-preview-container">
                  <img
                    className="thumb"
                    style={{ width: '110px', height: '110px' }}
                    src={referencePhoto.url}
                    alt="Your reference"
                  />
                  {referencePhoto.detection?.relative_bbox && (
                    <div
                      className="face-bbox"
                      style={{
                        left: `${referencePhoto.detection.relative_bbox.x}%`,
                        top: `${referencePhoto.detection.relative_bbox.y}%`,
                        width: `${referencePhoto.detection.relative_bbox.width}%`,
                        height: `${referencePhoto.detection.relative_bbox.height}%`,
                      }}
                      title="Detected face bounding box"
                    />
                  )}
                </div>
                <div className="stack" style={{ gap: '6px' }}>
                  <div style={{ fontWeight: 600 }}>{referencePhoto.name}</div>
                  {referencePhoto.detection?.face_detected ? (
                    <div className="row gap" style={{ color: 'var(--success)', fontSize: '13px' }}>
                      <CheckCircle2 size={15} />
                      <span>
                        Verified: {Math.round(referencePhoto.detection.confidence * 100)}% detection confidence
                      </span>
                    </div>
                  ) : referencePhoto.detection ? (
                    <div className="row gap" style={{ color: 'var(--critical)', fontSize: '13px' }}>
                      <AlertCircle size={15} />
                      <span>No face detected in this photo</span>
                    </div>
                  ) : null}
                  <button className="btn small" onClick={() => { URL.revokeObjectURL(referencePhoto.url); setReferencePhoto(null); }}>
                    <Trash2 size={14} /> Remove photo
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="row gap wrap">
              <label className="btn upload primary" aria-disabled={!biometricConsent || !profile.consentGiven}>
                <Upload size={16} /> Choose portrait photo
                <input type="file" accept="image/png,image/jpeg" hidden disabled={!biometricConsent || !profile.consentGiven} onChange={onPhoto} />
              </label>
            </div>
          )}
        </div>

        <div className="card stack">
          <h3>Consent status</h3>
          <p>{profile.consentGiven ? `Consent recorded on ${profile.consentDate}.` : 'Consent withdrawn. Scans are disabled.'}</p>
          <p className="muted small">Scans only run with consent for your own profile. The backend records consent changes in the audit log.</p>
          <button className="btn" onClick={toggleConsent}>{profile.consentGiven ? 'Withdraw consent' : 'Give consent'}</button>
          {profile.consentGiven && <button className="btn primary" onClick={() => { setPage('scans'); runScan(); }}>Run scan</button>}
        </div>
      </div>
    </div>
  );
}
