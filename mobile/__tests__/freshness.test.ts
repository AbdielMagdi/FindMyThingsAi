import { computeFreshnessReport, getFreshnessMeta } from '../src/utils/freshness';

const isoDaysAgo = (days: number): string => {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString();
};

describe('Temporal Location Intelligence (Freshness Engine)', () => {
  test('marks recently confirmed object as recently_verified with high score', () => {
    const report = computeFreshnessReport('obj-1', isoDaysAgo(1), {
      newer_location_image_exists: true,
      redetected_in_latest_scan: true,
    });

    expect(report.status).toBe('recently_verified');
    expect(report.score).toBeGreaterThanOrEqual(85);
    expect(report.disclaimer.toLowerCase()).toContain('last known');
  });

  test('marks item unconfirmed for 20 days as needs_verification', () => {
    const report = computeFreshnessReport('obj-2', isoDaysAgo(20));
    expect(report.status).toBe('needs_verification');
    expect(report.score).toBeGreaterThanOrEqual(45);
    expect(report.score).toBeLessThan(75);
  });

  test('marks item unconfirmed for 50 days as outdated', () => {
    const report = computeFreshnessReport('obj-3', isoDaysAgo(50));
    expect(report.status).toBe('outdated');
    expect(report.score).toBeLessThan(45);
  });

  test('marks item as possibly_moved if newer location scan did not detect it', () => {
    const report = computeFreshnessReport('obj-4', isoDaysAgo(2), {
      newer_location_image_exists: true,
      redetected_in_latest_scan: false,
    });

    expect(report.status).toBe('possibly_moved');
    expect(report.score).toBeLessThanOrEqual(42);
  });

  test('marks item as possibly_moved when a household member reports moving it', () => {
    const report = computeFreshnessReport('obj-5', isoDaysAgo(1), {
      reported_moved_by: 'Karthik Raj',
    });

    expect(report.status).toBe('possibly_moved');
    expect(report.score).toBeLessThanOrEqual(28);
    expect(report.factors.reported_moved_by).toBe('Karthik Raj');
  });

  test('provides valid visual metadata for all freshness statuses', () => {
    const statuses = [
      'recently_verified',
      'needs_verification',
      'possibly_moved',
      'outdated',
    ] as const;

    statuses.forEach((st) => {
      const meta = getFreshnessMeta(st);
      expect(meta.label.length).toBeGreaterThan(0);
      expect(meta.guidance.length).toBeGreaterThan(0);
    });
  });
});
