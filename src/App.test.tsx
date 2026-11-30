import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';

const mockUpdateServiceWorker = vi.fn().mockResolvedValue(undefined);
const mockSetNeedRefresh = vi.fn();
let mockNeedRefresh = false;

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [mockNeedRefresh, mockSetNeedRefresh],
    offlineReady: [false, vi.fn()],
    updateServiceWorker: mockUpdateServiceWorker,
  }),
}));

describe('App', () => {
  beforeEach(() => {
    mockNeedRefresh = false;
    mockUpdateServiceWorker.mockClear();
    mockSetNeedRefresh.mockClear();
  });

  it('renders the main title and hides the update banner by default', () => {
    render(<App />);

    expect(
      screen.getByRole('heading', { name: 'Ausmalbuch-Stift-Matcher' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText('Neue Daten / Update verfügbar'),
    ).not.toBeInTheDocument();
  });

  it('shows the update banner when needRefresh is true and triggers update on click', () => {
    mockNeedRefresh = true;

    render(<App />);

    expect(
      screen.getByText('Neue Daten / Update verfügbar'),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole('button', { name: 'Jetzt aktualisieren' }),
    );
    expect(mockUpdateServiceWorker).toHaveBeenCalledWith(true);
  });
});
