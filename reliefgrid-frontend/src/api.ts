import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAppStore } from './store';
import type { TokenResponse } from './types';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

let refreshPromise: Promise<string | null> | null = null;

async function tryRefreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    const { refreshToken, setAuth, logout } = useAppStore.getState();
    if (!refreshToken) {
      logout();
      return null;
    }
    try {
      const resp = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        logout();
        return null;
      }
      const data: TokenResponse = await resp.json();
      setAuth(data.access_token, data.refresh_token, data.user);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function apiFetch<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const state = useAppStore.getState();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && init.body && typeof init.body === 'string') {
    headers.set('Content-Type', 'application/json');
  }
  if (state.accessToken) {
    headers.set('Authorization', `Bearer ${state.accessToken}`);
  }

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new Error(
      `Cannot reach API server at ${API_BASE}. Make sure the backend is running and VITE_API_BASE_URL / CORS FRONTEND_URL are configured.`
    );
  }

  if (resp.status === 401 && state.refreshToken && !path.includes('/auth/login') && !path.includes('/auth/refresh')) {
    const newToken = await tryRefreshAccessToken();
    if (newToken) {
      headers.set('Authorization', `Bearer ${newToken}`);
      try {
        resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
      } catch {
        throw new Error(
          `Cannot reach API server at ${API_BASE}. Make sure the backend is running and VITE_API_BASE_URL / CORS FRONTEND_URL are configured.`
        );
      }
    }
  }

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      message = errBody?.error?.message || errBody?.detail || message;
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }

  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

export function useSseStream(): void {
  const accessToken = useAppStore((s) => s.accessToken);
  const setSseStatus = useAppStore((s) => s.setSseStatus);
  const patchLiveVehicle = useAppStore((s) => s.patchLiveVehicle);
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!accessToken) {
      setSseStatus('offline');
      return;
    }

    const url = `${API_BASE}/api/v1/stream?token=${encodeURIComponent(accessToken)}`;
    let es: EventSource | null = null;
    let closed = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (closed) return;
      setSseStatus('reconnecting');
      es = new EventSource(url);

      es.addEventListener('connected', () => {
        setSseStatus('live');
      });

      es.onopen = () => {
        setSseStatus('live');
      };

      es.addEventListener('vehicle_update', (ev) => {
        try {
          const data = JSON.parse((ev as MessageEvent).data);
          if (data?.id) patchLiveVehicle(data);
        } catch {
          // ignore malformed payload
        }
      });

      es.addEventListener('alert_update', () => {
        queryClient.invalidateQueries({ queryKey: ['alerts'] });
        queryClient.invalidateQueries({ queryKey: ['zones'] });
        queryClient.invalidateQueries({ queryKey: ['notifications'] });
      });

      es.addEventListener('order_update', () => {
        queryClient.invalidateQueries({ queryKey: ['orders'] });
        queryClient.invalidateQueries({ queryKey: ['requests'] });
        queryClient.invalidateQueries({ queryKey: ['vehicles'] });
        queryClient.invalidateQueries({ queryKey: ['notifications'] });
      });

      es.addEventListener('request_update', () => {
        queryClient.invalidateQueries({ queryKey: ['requests'] });
        queryClient.invalidateQueries({ queryKey: ['notifications'] });
      });

      es.addEventListener('agent_event', () => {
        queryClient.invalidateQueries({ queryKey: ['swarm-events'] });
        queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
      });

      es.onerror = () => {
        setSseStatus('reconnecting');
        es?.close();
        es = null;
        if (closed) return;
        retryTimer = setTimeout(async () => {
          if (closed) return;
          const refreshed = await tryRefreshAccessToken();
          // If accessToken changed, the effect re-runs with the new token automatically.
          if (!closed && (!refreshed || refreshed === accessToken)) {
            connect();
          }
        }, 4000);
      };
    };

    connect();

    return () => {
      closed = true;
      if (retryTimer) clearTimeout(retryTimer);
      es?.close();
      setSseStatus('offline');
    };
  }, [accessToken, patchLiveVehicle, queryClient, setSseStatus]);
}
