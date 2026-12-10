import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Bot, CloudRain, MapPin, ShieldAlert, ShieldCheck, Truck, Users } from 'lucide-react';
import { apiFetch } from '../api';
import { useAppStore } from '../store';
import type { Role, TokenResponse } from '../types';

export function homeRouteForRole(role: Role): string {
  if (role === 'DRIVER') return '/driver';
  if (role === 'REQUESTER') return '/requests';
  return '/dashboard';
}

const DEMO_ACCOUNTS: { role: Role; email: string; label: string; desc: string }[] = [
  { role: 'ADMIN', email: 'admin@demo.com', label: 'Try Demo: Admin', desc: 'Full command, users, fleet & agents' },
  { role: 'COORDINATOR', email: 'coord@demo.com', label: 'Try Demo: Coordinator', desc: 'Approve orders, route & dispatch' },
  { role: 'DRIVER', email: 'driver@demo.com', label: 'Try Demo: Driver', desc: 'Mobile trip console & GPS pings' },
  { role: 'REQUESTER', email: 'requester@demo.com', label: 'Try Demo: Requester', desc: '3-step relief request & tracking' },
];

export function LandingPage() {
  const { user, setAuth, pushToast } = useAppStore();
  const navigate = useNavigate();
  const [busyRole, setBusyRole] = useState<string | null>(null);

  const launchDemo = async (email: string, role: Role) => {
    setBusyRole(role);
    try {
      const data = await apiFetch<TokenResponse>('/api/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password: 'Demo@1234' }),
      });
      setAuth(data.access_token, data.refresh_token, data.user);
      pushToast(`Signed in as ${data.user.role}`, 'success');
      navigate(homeRouteForRole(data.user.role));
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : 'Demo login failed', 'error');
    } finally {
      setBusyRole(null);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 text-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <div className="flex items-center gap-2 text-xl font-bold text-sky-400">
          <ShieldCheck className="h-7 w-7" />
          <span>ReliefGrid</span>
        </div>
        <div className="flex items-center gap-3">
          {user ? (
            <Link
              to={homeRouteForRole(user.role)}
              className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold hover:bg-sky-500"
            >
              Open Workspace
            </Link>
          ) : (
            <>
              <Link to="/login" className="text-sm font-medium text-slate-300 hover:text-white">
                Login
              </Link>
              <Link to="/register" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold hover:bg-sky-500">
                Register
              </Link>
            </>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-16">
        <div className="grid gap-10 lg:grid-cols-2 lg:items-center">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-sky-500/40 bg-sky-500/10 px-3 py-1 text-xs font-semibold text-sky-300">
              <Bot className="h-3.5 w-3.5" /> Autonomous Emergency Response Swarm
            </span>
            <h1 className="mt-4 text-3xl font-extrabold tracking-tight sm:text-5xl">
              Coordinate disaster relief with explainable AI agents.
            </h1>
            <p className="mt-4 text-base text-slate-300 sm:text-lg">
              ReliefGrid connects field requesters, logistics coordinators, and frontline drivers through live Open-Meteo
              hazard scoring, OSRM safe corridor routing, and real-time Server-Sent Events fleet tracking.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to="/login"
                className="rounded-xl bg-sky-500 px-6 py-3 text-sm font-bold text-slate-950 hover:bg-sky-400"
              >
                Explore Demo Accounts
              </Link>
              <Link
                to="/register"
                className="rounded-xl border border-slate-700 px-6 py-3 text-sm font-semibold hover:bg-slate-800"
              >
                Field Sign Up
              </Link>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 shadow-2xl">
            <h2 className="text-base font-bold text-sky-300">One-Click Role Demos</h2>
            <p className="mt-1 text-xs text-slate-400">Jump straight into any role with seeded disaster telemetry.</p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {DEMO_ACCOUNTS.map((d) => (
                <button
                  key={d.role}
                  type="button"
                  disabled={busyRole === d.role}
                  onClick={() => launchDemo(d.email, d.role)}
                  className="rounded-xl border border-slate-700 bg-slate-800/70 p-3 text-left transition hover:border-sky-500 hover:bg-slate-800 disabled:opacity-50"
                >
                  <div className="text-sm font-bold text-white">{busyRole === d.role ? 'Signing in...' : d.label}</div>
                  <div className="mt-0.5 text-xs text-slate-400">{d.desc}</div>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: CloudRain, title: 'Weather Sentinel', text: 'Polls Open-Meteo rainfall & wind gusts to score zone hazards 0–100.' },
            { icon: MapPin, title: 'Safe Route Planner', text: 'Scores OSRM corridors and blocks ground dispatch through CRITICAL zones.' },
            { icon: Truck, title: 'Live Fleet Swarm', text: 'Real GPS pings + built-in route simulator streamed over SSE.' },
            { icon: ShieldAlert, title: 'Explainable Dispatch', text: 'Every agent decision logs plain-English reasoning for coordinators.' },
          ].map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
                <Icon className="h-6 w-6 text-sky-400" />
                <h3 className="mt-3 font-bold">{f.title}</h3>
                <p className="mt-1 text-sm text-slate-400">{f.text}</p>
              </div>
            );
          })}
        </div>
      </main>
    </div>
  );
}

export function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { setAuth, pushToast } = useAppStore();
  const navigate = useNavigate();

  const doLogin = async (loginEmail: string, loginPass: string) => {
    setError('');
    setLoading(true);
    try {
      const data = await apiFetch<TokenResponse>('/api/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email: loginEmail, password: loginPass }),
      });
      setAuth(data.access_token, data.refresh_token, data.user);
      pushToast(`Welcome back, ${data.user.full_name}`, 'success');
      navigate(homeRouteForRole(data.user.role));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Unable to sign in');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 sm:p-8">
        <Link to="/" className="flex items-center gap-2 text-lg font-bold text-sky-600 dark:text-sky-400">
          <ShieldCheck className="h-6 w-6" /> ReliefGrid
        </Link>
        <h1 className="mt-4 text-2xl font-bold">Sign in to ReliefGrid</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Use your account or click any one-click demo role below.</p>

        {error && (
          <div role="alert" className="mt-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/60 dark:text-red-300">
            {error}
          </div>
        )}

        <form
          className="mt-5 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            doLogin(email, password);
          }}
        >
          <div>
            <label className="block text-sm font-medium">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="coord@demo.com"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <div>
            <label className="block text-sm font-medium">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-sky-600 py-2.5 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
          >
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <div className="mt-3 flex justify-between text-xs">
          <Link to="/forgot-password" className="text-sky-600 hover:underline dark:text-sky-400">
            Forgot password?
          </Link>
          <Link to="/register" className="text-sky-600 hover:underline dark:text-sky-400">
            Create Driver / Requester account
          </Link>
        </div>

        <div className="mt-6 border-t border-slate-200 pt-4 dark:border-slate-800">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
            <Users className="h-3.5 w-3.5" /> Try Demo (Password: Demo@1234)
          </div>
          <div className="grid grid-cols-2 gap-2">
            {DEMO_ACCOUNTS.map((d) => (
              <button
                key={d.role}
                type="button"
                disabled={loading}
                onClick={() => doLogin(d.email, 'Demo@1234')}
                className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-left text-xs font-semibold hover:border-sky-500 hover:bg-sky-50 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700"
              >
                {d.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'REQUESTER' | 'DRIVER'>('REQUESTER');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { setAuth, pushToast } = useAppStore();
  const navigate = useNavigate();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data = await apiFetch<TokenResponse>('/api/v1/auth/register', {
        method: 'POST',
        body: JSON.stringify({ full_name: fullName, email, phone, password, role }),
      });
      setAuth(data.access_token, data.refresh_token, data.user);
      pushToast('Account created!', 'success');
      navigate(homeRouteForRole(data.user.role));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 sm:p-8">
        <Link to="/" className="flex items-center gap-2 text-lg font-bold text-sky-600 dark:text-sky-400">
          <ShieldCheck className="h-6 w-6" /> ReliefGrid
        </Link>
        <h1 className="mt-4 text-2xl font-bold">Register Field Account</h1>
        <p className="mt-1 text-sm text-slate-500">Public sign-up is open for Requesters and Drivers.</p>

        {error && <div className="mt-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

        <form onSubmit={submit} className="mt-5 space-y-3">
          <div>
            <label className="block text-sm font-medium">Full Name</label>
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          </div>
          <div>
            <label className="block text-sm font-medium">Email</label>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          </div>
          <div>
            <label className="block text-sm font-medium">Phone</label>
            <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91-..." className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          </div>
          <div>
            <label className="block text-sm font-medium">Role</label>
            <select value={role} onChange={(e) => setRole(e.target.value as 'REQUESTER' | 'DRIVER')} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
              <option value="REQUESTER">Field Requester (Request Supplies)</option>
              <option value="DRIVER">Relief Driver (Deliver Supplies)</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium">Password (min 6 chars)</label>
            <input type="password" minLength={6} required value={password} onChange={(e) => setPassword(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          </div>
          <button type="submit" disabled={loading} className="w-full rounded-lg bg-sky-600 py-2.5 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50">
            {loading ? 'Creating...' : 'Create Account'}
          </button>
        </form>
        <div className="mt-4 text-center text-xs">
          Already registered? <Link to="/login" className="text-sky-600 hover:underline">Sign in</Link>
        </div>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  const [params] = useSearchParams();
  const initialToken = params.get('token') || '';
  const [email, setEmail] = useState('');
  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState('');
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const requestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    try {
      const res = await apiFetch<{ message: string }>('/api/v1/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      setMsg(res.message);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Request failed');
    }
  };

  const completeReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    try {
      const res = await apiFetch<{ message: string }>('/api/v1/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      setMsg(res.message);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Reset failed');
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 sm:p-8">
        <h1 className="text-xl font-bold">Password Recovery</h1>
        <p className="mt-1 text-xs text-slate-500">In local dev, the reset link &amp; token are printed to the SwarmCore server log.</p>
        {msg && <div className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">{msg}</div>}
        {error && <div className="mt-3 rounded-lg bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950 dark:text-red-200">{error}</div>}

        <form onSubmit={requestReset} className="mt-4 space-y-3">
          <label className="block text-sm font-medium">Request Reset Link</label>
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="user@demo.com" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          <button type="submit" className="w-full rounded-lg bg-slate-900 py-2 text-sm font-semibold text-white dark:bg-sky-600">
            Send Reset Link
          </button>
        </form>

        <form onSubmit={completeReset} className="mt-6 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
          <label className="block text-sm font-medium">Have a Reset Token?</label>
          <input required value={token} onChange={(e) => setToken(e.target.value)} placeholder="Paste reset token" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          <input type="password" required minLength={6} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="New password (min 6 chars)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
          <button type="submit" className="w-full rounded-lg bg-sky-600 py-2 text-sm font-semibold text-white">
            Set New Password
          </button>
        </form>

        <div className="mt-4 text-center text-xs">
          <Link to="/login" className="text-sky-600 hover:underline">Back to Login</Link>
        </div>
      </div>
    </div>
  );
}
