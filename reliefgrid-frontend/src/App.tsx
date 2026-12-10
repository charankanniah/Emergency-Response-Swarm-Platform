import { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppLayout } from './components/Layout';
import { useAppStore } from './store';
import type { Role } from './types';
import { ForgotPasswordPage, LandingPage, LoginPage, RegisterPage, homeRouteForRole } from './pages/PublicPages';
import { AdminUsersPage, AlertsPage, DashboardPage, LiveMapPage, ProfilePage } from './pages/CorePages';
import { InventoryPage, OrdersPage, RequestsPage, RoutePlannerPage } from './pages/OperationsPages';
import { AgentsPage, DriverViewPage, FleetPage } from './pages/FleetAgentPages';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 5000 },
  },
});

function RequireAuth({ children }: { children: JSX.Element }) {
  const user = useAppStore((s) => s.user);
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function RequireRole({ roles, children }: { roles: Role[]; children: JSX.Element }) {
  const user = useAppStore((s) => s.user);
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeRouteForRole(user.role)} replace />;
  return children;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />

      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route path="/dashboard" element={<RequireRole roles={['ADMIN', 'COORDINATOR']}><DashboardPage /></RequireRole>} />
        <Route path="/map" element={<LiveMapPage />} />
        <Route path="/inventory" element={<RequireRole roles={['ADMIN', 'COORDINATOR']}><InventoryPage /></RequireRole>} />
        <Route path="/requests" element={<RequireRole roles={['ADMIN', 'COORDINATOR', 'REQUESTER']}><RequestsPage /></RequireRole>} />
        <Route path="/orders" element={<RequireRole roles={['ADMIN', 'COORDINATOR', 'DRIVER']}><OrdersPage /></RequireRole>} />
        <Route path="/routes" element={<RequireRole roles={['ADMIN', 'COORDINATOR']}><RoutePlannerPage /></RequireRole>} />
        <Route path="/fleet" element={<RequireRole roles={['ADMIN', 'COORDINATOR', 'DRIVER']}><FleetPage /></RequireRole>} />
        <Route path="/driver" element={<RequireRole roles={['ADMIN', 'DRIVER']}><DriverViewPage /></RequireRole>} />
        <Route path="/agents" element={<RequireRole roles={['ADMIN', 'COORDINATOR']}><AgentsPage /></RequireRole>} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/users" element={<RequireRole roles={['ADMIN']}><AdminUsersPage /></RequireRole>} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  const darkMode = useAppStore((s) => s.darkMode);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
  }, [darkMode]);

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
