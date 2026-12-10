import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { EmptyState, FreshnessBadge, ScreenHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { ObjectAssociation } from '../../types/api';
import { formatConfidence } from '../../utils/formatters';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'Recommendations'>;

export const RecommendationsScreen: React.FC<Props> = ({ navigation, route }) => {
  const { objectId, objectName } = route.params ?? {};
  const { activeHousehold } = useHousehold();
  const { showToast } = useToast();

  const [items, setItems] = useState<ObjectAssociation[]>([]);
  const [loading, setLoading] = useState(true);

  const loadRecommendations = useCallback(async () => {
    setLoading(true);
    try {
      const api = getApiService();
      if (objectId) {
        const res = await api.getRecommendationsForObject(objectId);
        setItems(res);
      } else if (activeHousehold) {
        const res = await api.getHouseholdRecommendations(activeHousehold.id);
        setItems(res);
      }
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Unable to load recommendations',
        'error'
      );
    } finally {
      setLoading(false);
    }
  }, [objectId, activeHousehold, showToast]);

  useEffect(() => {
    loadRecommendations();
  }, [loadRecommendations]);

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Related Recommendations"
        subtitle={
          objectName
            ? `Items associated with ${objectName}`
            : 'Co-stored & co-searched household bundles'
        }
        onBack={() => navigation.goBack()}
      />

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.content}>
          <View style={styles.evidenceBanner}>
            <Ionicons name="analytics-outline" size={18} color={COLORS.primary} />
            <Text style={styles.evidenceText}>
              Every recommendation is strictly backed by observed co-storage locations or
              shared search history — never arbitrary guesses.
            </Text>
          </View>

          {items.length === 0 ? (
            <EmptyState
              icon="sparkles-outline"
              title="No supporting patterns yet"
              message="As you store related items together or search for paired belongings, FindMyThings AI will learn and surface helpful connections here."
            />
          ) : (
            items.map((rec) => (
              <TouchableOpacity
                key={rec.id}
                style={styles.card}
                onPress={() =>
                  navigation.navigate('ObjectDetails', {
                    objectId: rec.related_object.id,
                  })
                }
              >
                <View style={styles.topRow}>
                  <View style={styles.pairTag}>
                    <Ionicons name="link" size={13} color={COLORS.primary} />
                    <Text style={styles.pairText} numberOfLines={1}>
                      {rec.source_object_name
                        ? `With ${rec.source_object_name}`
                        : 'Related Item'}
                    </Text>
                  </View>
                  <Text style={styles.strength}>
                    Match {formatConfidence(rec.strength_score)}
                  </Text>
                </View>

                <Text style={styles.name}>{rec.related_object.name}</Text>

                <View style={styles.locRow}>
                  <Ionicons name="location-outline" size={14} color={COLORS.primary} />
                  <Text style={styles.locText} numberOfLines={1}>
                    {rec.related_object.location_path}
                  </Text>
                </View>

                <Text style={styles.reason}>{rec.reason}</Text>

                <View style={styles.footer}>
                  <FreshnessBadge freshness={rec.related_object.freshness} compact />
                  <View style={styles.badges}>
                    {rec.co_location_count > 0 && (
                      <View style={styles.pill}>
                        <Text style={styles.pillText}>Same Storage</Text>
                      </View>
                    )}
                    {rec.co_search_count > 0 && (
                      <View style={styles.pill}>
                        <Text style={styles.pillText}>
                          Co-searched {rec.co_search_count}x
                        </Text>
                      </View>
                    )}
                  </View>
                </View>
              </TouchableOpacity>
            ))
          )}
        </ScrollView>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  content: { padding: SPACING.lg, paddingBottom: 44 },
  evidenceBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.primaryLight,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.lg,
  },
  evidenceText: { ...TYPOGRAPHY.caption, color: COLORS.primaryDark, flex: 1 },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
    gap: 5,
    ...SHADOWS.sm,
  },
  topRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  pairTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.full,
    flexShrink: 1,
  },
  pairText: { fontSize: 11, fontWeight: '700', color: COLORS.primary },
  strength: { ...TYPOGRAPHY.caption, fontWeight: '700', color: COLORS.successText },
  name: { ...TYPOGRAPHY.h3, color: COLORS.textPrimary },
  locRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  locText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, flex: 1 },
  reason: { ...TYPOGRAPHY.caption, color: COLORS.textPrimary },
  footer: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 4,
    flexWrap: 'wrap',
    gap: 6,
  },
  badges: { flexDirection: 'row', gap: 6 },
  pill: {
    backgroundColor: COLORS.surfaceSubtle,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: RADIUS.full,
  },
  pillText: { fontSize: 10, fontWeight: '600', color: COLORS.textSecondary },
});
