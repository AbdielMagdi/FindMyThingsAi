/**
 * Design system tokens for FindMyThings AI.
 * Clean, minimal, modern aesthetic with high legibility and semantic status colors.
 */
import { Platform, ViewStyle } from 'react-native';

export const COLORS = {
  // Brand & Primary
  primary: '#4F46E5',       // Indigo 600
  primaryDark: '#3730A3',   // Indigo 800
  primaryLight: '#EEF2FF',  // Indigo 50
  primarySoft: '#C7D2FE',   // Indigo 200
  accent: '#0EA5E9',        // Sky 500
  accentLight: '#E0F2FE',   // Sky 100

  // Neutrals
  navy: '#0F172A',          // Slate 900 (deep header / dark accents)
  textPrimary: '#0F172A',   // Slate 900
  textSecondary: '#475569', // Slate 600
  textMuted: '#94A3B8',     // Slate 400
  background: '#F8FAFC',    // Slate 50
  surface: '#FFFFFF',
  surfaceSubtle: '#F1F5F9', // Slate 100
  border: '#E2E8F0',        // Slate 200
  borderStrong: '#CBD5E1',  // Slate 300

  // Semantic / Freshness Status Colors
  success: '#10B981',       // Emerald 500 - Recently Verified
  successBg: '#ECFDF5',
  successText: '#065F46',

  warning: '#F59E0B',       // Amber 500 - Needs Verification
  warningBg: '#FFFBEB',
  warningText: '#92400E',

  caution: '#F97316',       // Orange 500 - Possibly Moved
  cautionBg: '#FFF7ED',
  cautionText: '#9A3412',

  danger: '#EF4444',        // Red 500 - Location Outdated / Destructive
  dangerBg: '#FEF2F2',
  dangerText: '#991B1B',

  info: '#3B82F6',
  infoBg: '#EFF6FF',
  infoText: '#1E40AF',

  white: '#FFFFFF',
  black: '#000000',
  overlay: 'rgba(15, 23, 42, 0.55)',
} as const;

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
} as const;

export const RADIUS = {
  xs: 6,
  sm: 10,
  md: 14,
  lg: 18,
  xl: 24,
  full: 9999,
} as const;

export const TYPOGRAPHY = {
  hero: {
    fontSize: 28,
    fontWeight: '700' as const,
    lineHeight: 34,
    letterSpacing: -0.5,
  },
  h1: {
    fontSize: 22,
    fontWeight: '700' as const,
    lineHeight: 28,
    letterSpacing: -0.3,
  },
  h2: {
    fontSize: 18,
    fontWeight: '700' as const,
    lineHeight: 24,
    letterSpacing: -0.2,
  },
  h3: {
    fontSize: 16,
    fontWeight: '600' as const,
    lineHeight: 22,
  },
  body: {
    fontSize: 14,
    fontWeight: '400' as const,
    lineHeight: 20,
  },
  bodyMedium: {
    fontSize: 14,
    fontWeight: '500' as const,
    lineHeight: 20,
  },
  bodySemibold: {
    fontSize: 14,
    fontWeight: '600' as const,
    lineHeight: 20,
  },
  caption: {
    fontSize: 12,
    fontWeight: '500' as const,
    lineHeight: 16,
  },
  micro: {
    fontSize: 11,
    fontWeight: '600' as const,
    lineHeight: 14,
    letterSpacing: 0.3,
  },
};

export const SHADOWS: Record<'sm' | 'md' | 'lg', ViewStyle> = {
  sm: Platform.select({
    ios: {
      shadowColor: '#0F172A',
      shadowOffset: { width: 0, height: 1 },
      shadowOpacity: 0.05,
      shadowRadius: 3,
    },
    android: { elevation: 1 },
    default: {
      boxShadow: '0px 1px 3px rgba(15, 23, 42, 0.06)',
    } as ViewStyle,
  }) as ViewStyle,
  md: Platform.select({
    ios: {
      shadowColor: '#0F172A',
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.08,
      shadowRadius: 10,
    },
    android: { elevation: 3 },
    default: {
      boxShadow: '0px 4px 12px rgba(15, 23, 42, 0.08)',
    } as ViewStyle,
  }) as ViewStyle,
  lg: Platform.select({
    ios: {
      shadowColor: '#4F46E5',
      shadowOffset: { width: 0, height: 8 },
      shadowOpacity: 0.18,
      shadowRadius: 16,
    },
    android: { elevation: 6 },
    default: {
      boxShadow: '0px 8px 20px rgba(79, 70, 229, 0.18)',
    } as ViewStyle,
  }) as ViewStyle,
};

export const BBOX_PALETTE = [
  '#4F46E5',
  '#10B981',
  '#F59E0B',
  '#EC4899',
  '#0EA5E9',
  '#8B5CF6',
  '#EF4444',
];
