// APP STATE: Centralized store synced with the FastAPI SQLite backend.
// Updates persist to the database and reflect across Dashboard, Findings, Remediation, and Scans.

import { createContext, useContext, useEffect, useState } from 'react';
import {
  computeExposureScore, TREND_HISTORY, initialProfile, initialSettings,
} from '../data/mockData';
import { startScan } from '../services/scanService';
import { apiFetch as fetch, getToken, setToken } from '../services/api';

const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

function usePersistentState(key, initialValue) {
  const sensitive = ['pg_findings', 'pg_remediation', 'pg_alerts', 'pg_scans', 'pg_profile'].includes(key);
  const [value, setValue] = useState(() => {
    try {
      if (key === 'pg_profile') return { ...initialProfile, fullName: '', email: '', phone: '', handles: {}, consentGiven: false };
      if (sensitive) return [];
      if (localStorage.getItem('pg_deleted') === 'true') {
        if (key === 'pg_profile') return { ...initialProfile, fullName: '', email: '', phone: '', consentGiven: false };
        if (['pg_findings', 'pg_remediation', 'pg_alerts', 'pg_scans'].includes(key)) return [];
      }
      const saved = localStorage.getItem(key);
      if (!saved) return initialValue;
      const parsed = JSON.parse(saved);
      // Validate schema consistency for findings to ensure maskedValue exists
      if (key === 'pg_findings' && Array.isArray(parsed)) {
        if (parsed.length !== initialValue.length || !parsed[0]?.maskedValue) {
          return initialValue;
        }
      }
      return parsed;
    } catch { return initialValue; }
  });
  useEffect(() => {
    try {
      if (sensitive) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(value));
    } catch { /* storage may be blocked */ }
  }, [key, value, sensitive]);
  return [value, setValue];
}

export function AppProvider({ children }) {
  // Reference photo stays in browser memory for this account session.
  const [referencePhoto, setReferencePhoto] = useState(null);
  const [authenticated, setAuthenticated] = useState(Boolean(getToken()));
  useEffect(() => {
    const expired = () => logout();
    window.addEventListener('pg-auth-expired', expired);
    return () => window.removeEventListener('pg-auth-expired', expired);
  }, [referencePhoto]);
  const login = () => { setBackendLoading(true); setAuthenticated(true); };
  const logout = () => { setToken(null); setAuthenticated(false); if (referencePhoto?.url) URL.revokeObjectURL(referencePhoto.url); setReferencePhoto(null); setFindings([]); setScans([]); setAlerts([]); setRemediation([]); setProfileState({ ...initialProfile, fullName: '', email: '', phone: '', handles: {}, consentGiven: false }); setBackendLoading(false); setBackendError(''); };
  const [page, setPage] = useState(() => localStorage.getItem('pg_deleted') === 'true' ? 'identity' : 'dashboard');

  const [findings, setFindings] = usePersistentState('pg_findings', []);
  const [remediation, setRemediation] = usePersistentState('pg_remediation', []);
  const [alerts, setAlerts] = usePersistentState('pg_alerts', []);
  const [scans, setScans] = usePersistentState('pg_scans', []);
  const [profile, setProfileState] = usePersistentState('pg_profile', initialProfile);
  const [settings, setSettings] = usePersistentState('pg_settings', initialSettings);
  const [demoMode, setDemoModeState] = useState('cached');
  const [connectorHealth, setConnectorHealth] = useState([]);
  const [backendScore, setBackendScore] = useState(null);
  const [backendTrend, setBackendTrend] = useState([]);
  const [latestScanMetadata, setLatestScanMetadata] = useState(null);
  const [backendLoading, setBackendLoading] = useState(Boolean(getToken()));
  const [backendError, setBackendError] = useState('');

  // Load live data from the SQLite backend on startup
  useEffect(() => {
    let cancelled = false;
    async function fetchBackendData() {
      setBackendLoading(true);
      setBackendError('');
      try {
        const [dashRes, profRes, findRes, remRes, scanRes, alertRes, demoModeRes, healthRes] = await Promise.allSettled([
          fetch('/api/dashboard').then((r) => r.json()),
          fetch('/api/profile').then((r) => r.json()),
          fetch('/api/findings').then((r) => r.json()),
          fetch('/api/remediation').then((r) => r.json()),
          fetch('/api/scans').then((r) => r.json()),
          fetch('/api/alerts').then((r) => r.json()),
          fetch('/api/settings/demo-mode').then((r) => r.json()),
          fetch('/api/health/connectors').then((r) => r.json()),
        ]);
        if (cancelled) return;

        if (demoModeRes.status === 'fulfilled' && demoModeRes.value.mode) {
          setDemoModeState(demoModeRes.value.mode);
        }
        if (healthRes.status === 'fulfilled' && healthRes.value.connectors) {
          setConnectorHealth(healthRes.value.connectors);
        }

        if (dashRes.status === 'fulfilled' && dashRes.value.exposureScore !== undefined) {
          setBackendScore(dashRes.value.exposureScore);
          if (Array.isArray(dashRes.value.trendHistory)) {
            setBackendTrend(dashRes.value.trendHistory);
          }
        } else {
          setBackendError('Could not load dashboard data from the backend.');
        }
        if (profRes.status === 'fulfilled' && profRes.value.fullName) {
          setProfileState(profRes.value);
        }
        if (findRes.status === 'fulfilled' && Array.isArray(findRes.value)) {
          setFindings(findRes.value);
        }
        if (remRes.status === 'fulfilled' && Array.isArray(remRes.value)) {
          setRemediation(remRes.value);
        }
        if (scanRes.status === 'fulfilled' && Array.isArray(scanRes.value)) {
          setScans(scanRes.value);
          if (scanRes.value.length) setLatestScanMetadata(scanRes.value[0]);
        }
        if (alertRes.status === 'fulfilled' && Array.isArray(alertRes.value)) {
          setAlerts(alertRes.value);
        }
      } catch (err) {
        if (!cancelled) setBackendError('Backend unavailable. Check the local API server.');
      } finally {
        if (!cancelled) setBackendLoading(false);
      }
    }

    if (authenticated) fetchBackendData();
    return () => { cancelled = true; };
  }, [authenticated]);

  // Theme configuration (defaults to dark for privacy product)
  const [theme, setTheme] = usePersistentState('pg_theme', 'dark');
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const apply = () => {
      document.documentElement.dataset.theme = theme === 'system' ? (media.matches ? 'dark' : 'light') : theme;
    };
    apply();
    media.addEventListener('change', apply);
    return () => media.removeEventListener('change', apply);
  }, [theme]);

  const [scanState, setScanState] = useState({ status: 'ready', progress: 0, currentSource: '', completedIndex: 0, error: '' });

  // Dynamic calculations: exposureScore is strictly derived from open findings
  const openFindings = findings.filter((f) => ['Open', 'Reviewing'].includes(f.status));
  const exposureScore = computeExposureScore(findings);
  const severityCounts = ['Critical', 'High', 'Medium', 'Low'].map((name) => ({
    name, value: openFindings.filter((f) => f.severity === name).length,
  }));
  const trendData = backendTrend.length > 0
    ? backendTrend.map((p, i) => (i === backendTrend.length - 1 ? { ...p, score: exposureScore } : p))
    : demoMode === 'cached'
      ? TREND_HISTORY.map((p, i) => (i === TREND_HISTORY.length - 1 ? { ...p, score: exposureScore } : p))
      : [{ label: 'Live Now', score: exposureScore }];
  const unreadAlerts = alerts.filter((a) => !a.read).length;

  // Sync profile update to backend
  const setProfile = async (newProfile) => {
    const response = await fetch('/api/profile', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(newProfile),
    });
    const saved = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(saved.detail || 'Profile could not be saved.');
    setProfileState(saved);
    localStorage.removeItem('pg_deleted');
    return saved;
  };

  // Sync finding status change to backend
  const setFindingStatus = async (id, status) => {
    try {
      const res = await fetch(`/api/findings/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Finding update failed.');
      setFindings((list) => list.map((f) => (f.id === id ? data.finding : f)));
      setBackendScore(data.exposureScore);
      setBackendError('');
    } catch (err) {
      setBackendError(err.message || 'Finding update failed.');
    }
  };

  const confirmFinding = async (id, decision) => {
    try {
      const res = await fetch(`/api/findings/${id}/confirm`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Confirmation failed.');
      setFindings((list) =>
        list.some((f) => f.id === id)
          ? list.map((f) => (f.id === id ? data.finding : f))
          : [...list, data.finding]
      );
      setBackendScore(data.exposureScore);
      setBackendError('');
      return data;
    } catch (err) { setBackendError(err.message || 'Confirmation failed.'); return null; }
  };

  const overrideClassification = async (id, severity) => {
    try {
      const res = await fetch(`/api/findings/${id}/classify`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ severity }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Classification update failed.');
      setFindings((list) =>
        list.some((f) => f.id === id)
          ? list.map((f) => (f.id === id ? data.finding : f))
          : [...list, data.finding]
      );
      setBackendScore(data.exposureScore);
      setBackendError('');
      return data;
    } catch (err) { setBackendError(err.message || 'Classification update failed.'); return null; }
  };

  const refreshRemediation = async () => {
    const res = await fetch('/api/remediation');
    if (res.ok) setRemediation(await res.json());
  };

  // Sync remediation action toggle to backend
  const toggleRemediation = async (id) => {
    const action = remediation.find((a) => a.id === id);
    if (!action) return;
    const completing = action.status !== 'Completed';

    try {
      const res = await fetch(`/api/remediation/${id}/toggle`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Remediation update failed.');
      setRemediation((list) => list.map((a) => (a.id === id ? data.action : a)));
      const linked = new Set(action.findingIds || []);
      if (action.findingId) linked.add(action.findingId);
      setFindings((list) => list.map((f) => (linked.has(f.id) ? { ...f, status: completing ? 'Resolved' : 'Open' } : f)));
      setBackendScore(data.exposureScore);
      setBackendError('');
    } catch (err) {
      setBackendError(err.message || 'Remediation update failed.');
    }
  };

  // Mark alert as read
  const markAlertRead = async (id, read = true) => {
    try {
      const res = await fetch(`/api/alerts/${id}/read`, { method: 'PATCH' });
      if (!res.ok) throw new Error('Alert update failed.');
      setAlerts((list) => list.map((a) => (a.id === id ? { ...a, read } : a)));
    } catch (err) {
      setBackendError(err.message || 'Alert update failed.');
    }
  };

  const markAllAlertsRead = async () => { await Promise.all(alerts.filter((a) => !a.read).map((a) => markAlertRead(a.id))); };
  const addAlert = (alert) => setAlerts((list) => [{ id: Date.now(), read: false, ...alert }, ...list]);

  // Run scan and persist to backend
  const runScan = async () => {
    if (scanState.status === 'scanning') return;
    setScanState({ status: 'scanning', progress: 0, currentSource: 'Starting...', completedIndex: 0, error: '' });
    try {
      const result = await startScan(profile);
      const [findRes, scanRes, alertRes, dashRes] = await Promise.all([
        fetch('/api/findings'), fetch('/api/scans'), fetch('/api/alerts'), fetch('/api/dashboard'),
      ]);
      if (![findRes, scanRes, alertRes, dashRes].every((res) => res.ok)) throw new Error('Could not refresh scan results.');
      const [newFindings, newScans, newAlerts, dashboard] = await Promise.all([
        findRes.json(), scanRes.json(), alertRes.json(), dashRes.json(),
      ]);
      setFindings(newFindings); setScans(newScans); setAlerts(newAlerts);
      setBackendScore(dashboard.exposureScore);
      if (Array.isArray(dashboard.trendHistory)) setBackendTrend(dashboard.trendHistory);
      setLatestScanMetadata(result.scan);
      setScanState({ status: result.scan.status === 'Failed' ? 'failed' : 'completed', progress: 100, currentSource: '', completedIndex: result.sourceDetails.length,
        sourceDetails: result.sourceDetails, error: result.scan.error || '' });
    } catch (err) {
      setScanState({ status: 'failed', progress: 0, currentSource: '', error: err.message });
    }
  };

  const setDemoMode = async (mode) => {
    try {
      const res = await fetch('/api/settings/demo-mode', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode }),
      });
      if (!res.ok) throw new Error('Mode could not be changed.');
      setDemoModeState(mode);
      await refreshConnectorHealth();
      setBackendError('');
    } catch (err) {
      setBackendError(err.message || 'Mode could not be changed.');
    }
  };

  const refreshConnectorHealth = async () => {
    try {
      const res = await fetch('/api/health/connectors');
      if (res.ok) {
        const data = await res.json();
        setConnectorHealth(data.connectors || []);
      }
    } catch (err) {
      console.warn('Connector health check failed:', err);
    }
  };

  const value = {
    authenticated, login, logout,
    backendLoading, backendError,
    page, setPage, findings, remediation, alerts, scans, profile, settings, referencePhoto, scanState,
    exposureScore, openFindings, severityCounts, trendData, unreadAlerts,
    demoMode, setDemoMode, connectorHealth, refreshConnectorHealth, latestScanMetadata,
    setFindingStatus, confirmFinding, overrideClassification, refreshRemediation, toggleRemediation, markAlertRead, markAllAlertsRead,
    runScan, setProfile, setSettings, setReferencePhoto,
    setScanState, theme, setTheme,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
