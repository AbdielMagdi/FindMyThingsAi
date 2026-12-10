/**
 * Temporal Location Intelligence helpers.
 * Calculates and formats location freshness honestly — never claiming an object
 * is guaranteed to be at a location solely from a historical observation.
 */
import { FreshnessFactors, FreshnessReport, FreshnessStatus } from '../types/api';
import { COLORS } from './theme';

export interface FreshnessVisualMeta {
  status: FreshnessStatus;
  label: string;
  shortLabel: string;
  color: string;
  bgColor: string;
  textColor: string;
  iconName: 'checkmark-circle' | 'time' | 'swap-horizontal' | 'alert-circle';
  guidance: string;
}

export const FRESHNESS_META: Record<FreshnessStatus, FreshnessVisualMeta> = {
  recently_verified: {
    status: 'recently_verified',
    label: 'Recently Verified',
    shortLabel: 'Verified',
    color: COLORS.success,
    bgColor: COLORS.successBg,
    textColor: COLORS.successText,
    iconName: 'checkmark-circle',
    guidance:
      'Last recorded recently. Physical presence is still subject to unlogged household movement.',
  },
  needs_verification: {
    status: 'needs_verification',
    label: 'Needs Verification',
    shortLabel: 'Verify',
    color: COLORS.warning,
    bgColor: COLORS.warningBg,
    textColor: COLORS.warningText,
    iconName: 'time',
    guidance:
      'It has been a while since this location was confirmed. Capture a fresh photo or confirm manually.',
  },
  possibly_moved: {
    status: 'possibly_moved',
    label: 'Possibly Moved',
    shortLabel: 'Maybe Moved',
    color: COLORS.caution,
    bgColor: COLORS.cautionBg,
    textColor: COLORS.cautionText,
    iconName: 'swap-horizontal',
    guidance:
      'A newer scan or household report suggests this item may no longer be in its last recorded spot.',
  },
  outdated: {
    status: 'outdated',
    label: 'Location Outdated',
    shortLabel: 'Outdated',
    color: COLORS.danger,
    bgColor: COLORS.dangerBg,
    textColor: COLORS.dangerText,
    iconName: 'alert-circle',
    guidance:
      'Last confirmation is outdated. Please verify this item before relying on the recorded location.',
  },
};

/**
 * Deterministic client-side freshness calculation mirroring the backend
 * Temporal Location Intelligence scoring model (0-100).
 */
export function computeFreshnessReport(
  objectId: string,
  lastVerifiedAt: string,
  factorsInput?: Partial<Omit<FreshnessFactors, 'days_since_verification'>>
): FreshnessReport {
  const verifiedDate = new Date(lastVerifiedAt);
  const now = new Date();
  const diffMs = Math.max(0, now.getTime() - verifiedDate.getTime());
  const daysSince = Math.floor(diffMs / (1000 * 60 * 60 * 24));

  const newerImage = factorsInput?.newer_location_image_exists ?? false;
  const redetected = factorsInput?.redetected_in_latest_scan ?? true;
  const reportedMovedBy = factorsInput?.reported_moved_by ?? null;

  // Base decay: lose ~1.8 points per day since last verification
  let score = Math.max(5, Math.round(100 - daysSince * 1.8));

  // Penalize if a newer photo of this storage location did not detect the item
  if (newerImage && !redetected) {
    score = Math.min(score, 42);
  }
  // Strong penalty if a household member reported moving it
  if (reportedMovedBy) {
    score = Math.min(score, 28);
  }
  // Boost slightly if re-detected in the newest scan
  if (newerImage && redetected && !reportedMovedBy) {
    score = Math.min(100, score + 8);
  }

  let status: FreshnessStatus;
  if (reportedMovedBy || (newerImage && !redetected)) {
    status = 'possibly_moved';
  } else if (score >= 75 && daysSince <= 14) {
    status = 'recently_verified';
  } else if (score >= 45 && daysSince <= 35) {
    status = 'needs_verification';
  } else {
    status = 'outdated';
  }

  const meta = FRESHNESS_META[status];

  return {
    object_id: objectId,
    score,
    status,
    label: meta.label,
    disclaimer:
      'Based on the latest recorded observation. FindMyThings AI tracks last known locations rather than guaranteeing live physical presence.',
    factors: {
      days_since_verification: daysSince,
      newer_location_image_exists: newerImage,
      redetected_in_latest_scan: redetected,
      reported_moved_by: reportedMovedBy,
    },
    last_verified_at: lastVerifiedAt,
  };
}

export function getFreshnessMeta(status: FreshnessStatus): FreshnessVisualMeta {
  return FRESHNESS_META[status] ?? FRESHNESS_META.needs_verification;
}
