export const API_BASE = '';

export async function api(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.success === false) {
    throw new Error(data.error || `Request failed: ${res.status}`);
  }
  return data;
}

export function moneyNumber(value) {
  return Number(value || 0).toLocaleString();
}
