import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import { Image, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { InventoryObject } from '../types/api';
import { formatConfidence, formatRelativeTime } from '../utils/formatters';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../utils/theme';
import { FreshnessBadge } from './FreshnessBadge';

interface ObjectCardProps {
  item: InventoryObject;
  onPress: () => void;
  relevanceScore?: number;
  matchType?: string;
  matchedSnippet?: string | null;
  compact?: boolean;
}

export const ObjectCard: React.FC<ObjectCardProps> = ({
  item,
  onPress,
  relevanceScore,
  matchType,
  matchedSnippet,
  compact = false,
}) => {
  const [imgFailed, setImgFailed] = useState(false);

  return (
    <TouchableOpacity
      activeOpacity={0.82}
      onPress={onPress}
      style={[styles.card, compact && styles.compactCard]}
    >
      <View style={[styles.thumbWrap, compact && styles.compactThumb]}>
        {item.primary_image_url && !imgFailed ? (
          <Image
            source={{ uri: item.primary_image_url }}
            style={styles.thumb}
            onError={() => setImgFailed(true)}
          />
        ) : (
          <View style={styles.thumbPlaceholder}>
            <Ionicons
              name={item.is_document ? 'document-text-outline' : 'cube-outline'}
              size={28}
              color={COLORS.primary}
            />
          </View>
        )}
        {item.is_document && (
          <View style={styles.docPill}>
            <Text style={styles.docPillText}>OCR</Text>
          </View>
        )}
      </View>

      <View style={styles.content}>
        <View style={styles.topRow}>
          <Text style={styles.name} numberOfLines={1}>
            {item.name}
          </Text>
          {relevanceScore !== undefined && (
            <View style={styles.matchPill}>
              <Text style={styles.matchText}>
                {formatConfidence(relevanceScore)}
              </Text>
            </View>
          )}
        </View>

        <View style={styles.metaRow}>
          <Text style={styles.category}>{item.category}</Text>
          {matchType && (
            <Text style={styles.matchType}>· {matchType.toUpperCase()}</Text>
          )}
        </View>

        <View style={styles.locationRow}>
          <Ionicons name="location-outline" size={13} color={COLORS.primary} />
          <Text style={styles.locationText} numberOfLines={1}>
            {item.location_path}
          </Text>
        </View>

        {matchedSnippet ? (
          <Text style={styles.snippet} numberOfLines={2}>
            {matchedSnippet}
          </Text>
        ) : null}

        <View style={styles.footerRow}>
          <FreshnessBadge freshness={item.freshness} compact />
          <Text style={styles.verifiedText}>
            Verified {formatRelativeTime(item.last_verified_at)}
          </Text>
        </View>
      </View>
    </TouchableOpacity>
  );
};

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    marginBottom: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: SPACING.md,
    ...SHADOWS.sm,
  },
  compactCard: {
    padding: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  thumbWrap: {
    width: 78,
    height: 78,
    borderRadius: RADIUS.md,
    overflow: 'hidden',
    backgroundColor: COLORS.primaryLight,
    position: 'relative',
  },
  compactThumb: {
    width: 62,
    height: 62,
  },
  thumb: {
    width: '100%',
    height: '100%',
    resizeMode: 'cover',
  },
  thumbPlaceholder: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  docPill: {
    position: 'absolute',
    bottom: 4,
    right: 4,
    backgroundColor: COLORS.navy,
    paddingHorizontal: 5,
    paddingVertical: 1,
    borderRadius: 4,
  },
  docPillText: {
    color: COLORS.white,
    fontSize: 9,
    fontWeight: '700',
  },
  content: {
    flex: 1,
    justifyContent: 'space-between',
    gap: 3,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
  },
  name: {
    ...TYPOGRAPHY.h3,
    color: COLORS.textPrimary,
    flex: 1,
  },
  matchPill: {
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: RADIUS.full,
  },
  matchText: {
    ...TYPOGRAPHY.micro,
    color: COLORS.primary,
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  category: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
  },
  matchType: {
    ...TYPOGRAPHY.micro,
    color: COLORS.accent,
  },
  locationRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  locationText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textPrimary,
    flex: 1,
  },
  snippet: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    fontStyle: 'italic',
  },
  footerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 4,
    gap: SPACING.sm,
  },
  verifiedText: {
    fontSize: 11,
    color: COLORS.textMuted,
  },
});
