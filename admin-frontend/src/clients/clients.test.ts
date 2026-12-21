import { describe, expect, it } from 'vitest';

import { CLIENT_DASHBOARDS, clientDashboard } from '.';

describe('client dashboards registry', () => {
  it('finds Camaleon under its store slug', () => {
    expect(clientDashboard('camaleonpayyans')?.name).toBe('Camaleon Payyans');
  });

  it('has no entry for other stores or no store', () => {
    expect(clientDashboard('demo')).toBeUndefined();
    expect(clientDashboard(null)).toBeUndefined();
    expect(clientDashboard(undefined)).toBeUndefined();
  });

  it('keys every client by a store slug (lower-case, no spaces)', () => {
    for (const slug of Object.keys(CLIENT_DASHBOARDS)) expect(slug).toMatch(/^[a-z0-9-]+$/);
  });
});
