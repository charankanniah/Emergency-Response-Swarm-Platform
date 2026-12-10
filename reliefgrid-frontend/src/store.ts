import { create } from 'zustand';
import type { User, Vehicle } from './types';

export interface ToastMsg {
  id: string;
  title: string;
  type: 'info' | 'success' | 'error' | 'warn';
}

export type LiveVehicleOverride = Partial<Vehicle> & { _sseTs: number };

interface AppState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  darkMode: boolean;
  tourCompleted: boolean;
  sseStatus: 'live' | 'reconnecting' | 'offline';
  searchQuery: string;
  toasts: ToastMsg[];
  liveVehicleOverrides: Record<number, LiveVehicleOverride>;
  setAuth: (accessToken: string, refreshToken: string, user: User) => void;
  setUser: (user: User) => void;
  logout: () => void;
  toggleDarkMode: () => void;
  completeTour: () => void;
  resetTour: () => void;
  setSseStatus: (s: 'live' | 'reconnecting' | 'offline') => void;
  setSearchQuery: (q: string) => void;
  pushToast: (title: string, type?: ToastMsg['type']) => void;
  dismissToast: (id: string) => void;
  patchLiveVehicle: (v: Partial<Vehicle> & { id: number }) => void;
}

function safeGet(key: string): string | null {
  try {
    return typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function' ? localStorage.getItem(key) : null;
  } catch {
    return null;
  }
}

function safeSet(key: string, value: string): void {
  try {
    if (typeof localStorage !== 'undefined' && typeof localStorage.setItem === 'function') {
      localStorage.setItem(key, value);
    }
  } catch {
    // ignore storage errors in restricted environments
  }
}

function safeRemove(key: string): void {
  try {
    if (typeof localStorage !== 'undefined' && typeof localStorage.removeItem === 'function') {
      localStorage.removeItem(key);
    }
  } catch {
    // ignore
  }
}

const storedAuth = (() => {
  try {
    const raw = safeGet('reliefgrid_auth');
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
})();

const initialDark = safeGet('reliefgrid_dark') === 'true';
const initialTour = safeGet('reliefgrid_tour_done') === 'true';

export const useAppStore = create<AppState>((set, get) => ({
  accessToken: storedAuth.accessToken || null,
  refreshToken: storedAuth.refreshToken || null,
  user: storedAuth.user || null,
  darkMode: initialDark,
  tourCompleted: initialTour,
  sseStatus: 'offline',
  searchQuery: '',
  toasts: [],
  liveVehicleOverrides: {},

  setAuth: (accessToken, refreshToken, user) => {
    safeSet('reliefgrid_auth', JSON.stringify({ accessToken, refreshToken, user }));
    set({ accessToken, refreshToken, user });
  },

  setUser: (user) => {
    const { accessToken, refreshToken } = get();
    safeSet('reliefgrid_auth', JSON.stringify({ accessToken, refreshToken, user }));
    set({ user });
  },

  logout: () => {
    safeRemove('reliefgrid_auth');
    set({ accessToken: null, refreshToken: null, user: null, sseStatus: 'offline', liveVehicleOverrides: {} });
  },

  toggleDarkMode: () => {
    const next = !get().darkMode;
    safeSet('reliefgrid_dark', String(next));
    set({ darkMode: next });
  },

  completeTour: () => {
    safeSet('reliefgrid_tour_done', 'true');
    set({ tourCompleted: true });
  },

  resetTour: () => {
    safeRemove('reliefgrid_tour_done');
    set({ tourCompleted: false });
  },

  setSseStatus: (sseStatus) => set({ sseStatus }),
  setSearchQuery: (searchQuery) => set({ searchQuery }),

  pushToast: (title, type = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    set((s) => ({ toasts: [...s.toasts.slice(-4), { id, title, type }] }));
    setTimeout(() => {
      get().dismissToast(id);
    }, 4200);
  },

  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),

  patchLiveVehicle: (v) =>
    set((s) => ({
      liveVehicleOverrides: {
        ...s.liveVehicleOverrides,
        [v.id]: { ...(s.liveVehicleOverrides[v.id] || {}), ...v, _sseTs: Date.now() },
      },
    })),
}));
