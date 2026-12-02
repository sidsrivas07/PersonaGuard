import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { computeExposureScore } from '../data/mockData';
import { apiFetch, getToken, setToken } from '../services/api';
import FindingsTable from '../components/FindingsTable';
import FindingDetail from '../components/FindingDetail';

vi.mock('../context/AppContext', () => ({
  useApp: () => ({
    findings: [
      {
        id: 101,
        title: 'Listed address',
        source: 'Sandbox Directory',
        category: 'Personal details',
        severity: 'High',
        dateFound: '2026-12-02',
        recommendedAction: 'Request removal',
        maskedValue: '42 Fiction Lane',
        status: 'Open',
        confidence: 92,
        url: 'http://localhost:9000/directory/m1-phone',
        classificationReason: 'phone number and full name on a public page',
        classificationConfidence: 85,
      },
    ],
    setFindingStatus: vi.fn(),
    confirmFinding: vi.fn(),
    overrideClassification: vi.fn(),
    refreshRemediation: vi.fn(),
    demoMode: 'sandbox',
  }),
}));

describe('PersonaGuard Frontend core checks', () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it('excludes needs_confirmation findings from computeExposureScore', () => {
    const score = computeExposureScore([
      { severity: 'Critical', status: 'needs_confirmation' },
      { severity: 'High', status: 'Open' },
      { severity: 'Medium', status: 'Resolved' },
    ]);
    expect(score).toBe(3);
  });

  it('clears token and dispatches pg-auth-expired on 401', async () => {
    setToken('secret-jwt');
    const handler = vi.fn();
    window.addEventListener('pg-auth-expired', handler);
    vi.spyOn(window, 'fetch').mockResolvedValue(new Response(null, { status: 401 }));

    const res = await apiFetch('/api/profile');
    expect(res.status).toBe(401);
    expect(getToken()).toBeNull();
    expect(handler).toHaveBeenCalledTimes(1);
    window.removeEventListener('pg-auth-expired', handler);
  });

  it('renders Is this you? controls for needs_confirmation and invokes onConfirm', () => {
    const onConfirm = vi.fn();
    render(
      <FindingsTable
        findings={[
          {
            id: 7,
            title: 'Possible name match',
            source: 'Public web search',
            category: 'Social profile',
            severity: 'Low',
            dateFound: '2026-12-02',
            recommendedAction: 'Confirm',
            status: 'needs_confirmation',
          },
        ]}
        onSelect={vi.fn()}
        onConfirm={onConfirm}
      />
    );

    fireEvent.click(screen.getByText('Yes'));
    fireEvent.click(screen.getByText('No'));
    fireEvent.click(screen.getByText('Not sure'));
    expect(onConfirm).toHaveBeenNthCalledWith(1, 7, 'yes');
    expect(onConfirm).toHaveBeenNthCalledWith(2, 7, 'no');
    expect(onConfirm).toHaveBeenNthCalledWith(3, 7, 'not_sure');
  });

  it('requires user-supplied recipient in takedown panel without auto-filling', () => {
    render(<FindingDetail findingId={101} onClose={vi.fn()} />);
    const recipientInput = screen.getByLabelText(/Recipient email/i);
    expect(recipientInput).toHaveValue('');
    const createBtn = screen.getByRole('button', { name: /Create takedown draft/i });
    expect(createBtn).toBeDisabled();

    fireEvent.change(recipientInput, { target: { value: 'privacy@example.invalid' } });
    expect(createBtn).toBeEnabled();
  });
});
