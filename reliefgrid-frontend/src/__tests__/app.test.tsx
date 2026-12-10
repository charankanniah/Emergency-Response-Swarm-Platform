import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { LoginPage, LandingPage, homeRouteForRole } from '../pages/PublicPages';
import { SeverityBadge } from '../components/Layout';
import { useAppStore } from '../store';

describe('ReliefGrid UI & Store', () => {
  it('routes each role to its proper home view', () => {
    expect(homeRouteForRole('ADMIN')).toBe('/dashboard');
    expect(homeRouteForRole('COORDINATOR')).toBe('/dashboard');
    expect(homeRouteForRole('DRIVER')).toBe('/driver');
    expect(homeRouteForRole('REQUESTER')).toBe('/requests');
  });

  it('renders LandingPage with ReliefGrid branding and demo buttons', () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getByText('ReliefGrid')).toBeInTheDocument();
    expect(screen.getByText('Try Demo: Admin')).toBeInTheDocument();
    expect(screen.getByText('Try Demo: Coordinator')).toBeInTheDocument();
    expect(screen.getByText('Try Demo: Driver')).toBeInTheDocument();
    expect(screen.getByText('Try Demo: Requester')).toBeInTheDocument();
  });

  it('renders LoginPage with all 4 demo quick-login buttons', () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );
    expect(screen.getByText('Sign in to ReliefGrid')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Try Demo:/i })).toHaveLength(4);
  });

  it('renders severity badges and toggles dark mode in store', () => {
    render(<SeverityBadge severity="CRITICAL" />);
    expect(screen.getByText('CRITICAL')).toBeInTheDocument();

    const prev = useAppStore.getState().darkMode;
    useAppStore.getState().toggleDarkMode();
    expect(useAppStore.getState().darkMode).toBe(!prev);
  });
});
