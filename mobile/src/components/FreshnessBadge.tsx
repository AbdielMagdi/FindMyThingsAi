import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { FreshnessReport } from '../types/api';
import { getFreshnessMeta } from '../utils/freshness';
import { RADIUS, SPACING, TYPOGRAPHY } from '../utils/theme';

interface FreshnessBadgeProps {
  freshness: FreshnessReport;
  compact?: boolean;
  showScore?: boolean;
}

export const FreshnessBadge: React.FC<FreshnessBadgeProps> = ({
  freshness,
  compact = false,
  showScore = false,
}) => {
  const meta = getFreshnessMeta(freshness.status);

  return (
    <View
      style={[
        styles.badge,
        { backgroundColor: meta.bgColor },
        compact && styles.compact,
      ]}
    >
      <Ionicons name={meta.iconName} size={compact ? 12 : 14} color={meta.color} />
      <Text
        style={[
          styles.label,
          { color: meta.textColor },
          compact && styles.compactText,
        ]}
        numberOfLines={1}
      >
        {compact ? meta.shortLabel : meta.label}
      </Text>
      {showScore && (
        <Text style={[styles.score, { color: meta.textColor }]}>
          · {freshness.score}%
        </Text>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: 4,
    paddingHorizontal: SPACING.sm,
    paddingVertical: 4,
    borderRadius: RADIUS.full,
  },
  compact: {
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  label: {
    ...TYPOGRAPHY.micro,
  },
  compactText: {
    fontSize: 10,
  },
  score: {
    ...TYPOGRAPHY.micro,
    opacity: 0.85,
  },
});
