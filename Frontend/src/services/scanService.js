// Service layer for backend scans and optional face matching.
import { apiFetch as fetch } from './api';


// Findings discovered per source during the audit
export const SOURCE_FINDINGS_COUNT = {
  'LinkedIn (public)': 4,
  'Personal blog, 2019': 4,
  'Breach database': 3,
  'GitHub (public)': 3,
  'Public web search': 11,
  'Simulated demo dataset': 2,
};

/**
 * Simulated scan. Calls onProgress(percent, sourceName, completedIndex) after each source,
 * then resolves with a scan summary. Rejects if simulateFailure is true.
 */
export async function startScan(profile) {
  const res = await fetch('/api/scans/run-live', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ subject: { fullName: profile.fullName, email: profile.email } }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `Scan failed: ${res.status}`);
  return data;
}

/**
 * Fetch current DEMO_MODE setting from backend.
 */
export async function fetchDemoMode() {
  try {
    const res = await fetch('/api/settings/demo-mode');
    if (res.ok) {
      const data = await res.json();
      return data.mode;
    }
  } catch (err) {
    console.warn('Could not fetch demo mode from backend:', err);
  }
  return 'cached';
}

/**
 * Update DEMO_MODE setting on backend.
 */
export async function updateDemoMode(mode) {
  const res = await fetch('/api/settings/demo-mode', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
  });
  if (!res.ok) {
    throw new Error(`Failed to update demo mode: ${res.statusText}`);
  }
  return res.json();
}

/**
 * Fetch health of all registered connectors.
 */
export async function fetchConnectorHealth() {
  try {
    const res = await fetch('/api/health/connectors');
    if (res.ok) {
      return await res.json();
    }
  } catch (err) {
    console.warn('Could not fetch connector health:', err);
  }
  return { mode: 'cached', connectors: [] };
}

/**
 * Validate a reference photo with the Python face-matching module.
 */
export async function detectFace(file, consentGiven = false) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('consent_given', String(consentGiven));

  const response = await fetch('/api/detect-face', {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || `Face detection failed: ${response.status}`);
  }

  return response.json();
}

/**
 * Perform real face-matching against candidate images via FastAPI + InsightFace.
 * Falls back gracefully to simulation if backend is unavailable.
 */
export async function fetchImageMatches({ threshold = 0.45, referenceFile = null, consentGiven = false } = {}) {
  if (!referenceFile || !consentGiven) throw new Error('Your photo and biometric consent are required.');
  try {
    const formData = new FormData();
    formData.append('threshold', String(threshold));
    formData.append('consent_given', String(consentGiven));
    if (referenceFile) {
      formData.append('reference', referenceFile);
    }

    const response = await fetch('/api/match-face', {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `Match API error ${response.status}`);
    }

    const data = await response.json();
    if (data.success && Array.isArray(data.matches)) {
      return {
        isLive: true,
        threshold: data.threshold_used,
        totalCandidates: data.total_candidates,
        positiveMatches: data.positive_matches,
        matches: data.matches,
      };
    }
  } catch (err) {
    console.warn('Local face matching service unavailable:', err);
    return { isLive: false, threshold, totalCandidates: 0, positiveMatches: 0, matches: [], error: err.message };
  }
  return { isLive: false, threshold, totalCandidates: 0, positiveMatches: 0, matches: [], error: 'Local face matching unavailable.' };
}
