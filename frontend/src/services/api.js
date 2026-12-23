import { buildMockAnalysisResponse } from '../data/mockData';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';

export function getApiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return (configured ? String(configured) : DEFAULT_BASE_URL).replace(/\/+$/, '');
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 6000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export async function checkHealth() {
  const baseUrl = getApiBaseUrl();
  const res = await fetchWithTimeout(`${baseUrl}/health`, { method: 'GET' }, 3500);
  if (!res.ok) {
    throw new Error(`Health check failed (${res.status})`);
  }
  return res.json();
}

export async function fetchHistory(limit = 20) {
  const baseUrl = getApiBaseUrl();
  const res = await fetchWithTimeout(
    `${baseUrl}/api/v1/history?limit=${encodeURIComponent(limit)}`,
    { method: 'GET' },
    5000
  );
  if (!res.ok) {
    throw new Error(`Failed to load history (${res.status})`);
  }
  return res.json();
}

export async function analyzeEmail(payload, { allowMockFallback = true } = {}) {
  const baseUrl = getApiBaseUrl();
  const requestBody = {
    subject: payload.subject.trim(),
    body: payload.body.trim(),
  };
  if (payload.sender && payload.sender.trim()) {
    requestBody.sender = payload.sender.trim();
  }

  try {
    const res = await fetchWithTimeout(
      `${baseUrl}/api/v1/analyze`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestBody),
      },
      10000
    );

    if (!res.ok) {
      let detail = `Analysis request failed (${res.status})`;
      try {
        const errJson = await res.json();
        if (typeof errJson.detail === 'string') {
          detail = errJson.detail;
        } else if (Array.isArray(errJson.detail) && errJson.detail[0]?.msg) {
          detail = errJson.detail[0].msg;
        }
      } catch {
        // Ignore JSON parse errors on non-JSON responses
      }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }

    const data = await res.json();
    return { data, usedMock: false };
  } catch (err) {
    // Never mask explicit 4xx validation errors with mock data
    if (err?.status >= 400 && err?.status < 500) {
      throw err;
    }
    if (!allowMockFallback) {
      throw err;
    }
    // Simulated brief processing delay when demonstrating offline with mock data
    await new Promise((resolve) => setTimeout(resolve, 420));
    return { data: buildMockAnalysisResponse(requestBody), usedMock: true };
  }
}
