import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { AppButton, EmptyState, FreshnessBadge, ScreenHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { FreshnessReport, LocationObservation } from '../../types/api';
import {
  formatConfidence,
  formatDateTime,
  formatRelativeTime,
  getObservationLabel,
} from '../../utils/formatters';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'LocationHistory'>;

export const LocationHistoryScreen: React.FC<Props> = ({ navigation, route }) => {
  const { objectId, objectName } = route.params;
  const { canEditInventory, bumpInventoryRevision } = useHousehold();
  const { showToast } = useToast();

  const [history, setHistory] = useState<LocationObservation[]>([]);
  const [freshness, setFreshness] = useState<FreshnessReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [confirming, setConfirming] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const api = getApiService();
      const [obs, fresh] = await Promise.all([
        api.getLocationHistory(objectId),
        api.getFreshnessReport(objectId),
      ]);
      setHistory(obs);
      setFreshness(fresh);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not load history', 'error');
    } finally {
      setLoading(false);
    }
  }, [objectId, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleConfirmNow = async () => {
    setConfirming(true);
    try {
      await getApiService().verifyObjectLocation(
        objectId,
        'Location confirmed from Location History timeline.'
      );
      bumpInventoryRevision();
      showToast('Timestamped confirmation added!', 'success');
      await loadData();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Confirmation failed', 'error');
    } finally {
      setConfirming(false);
    }
  };

  const getObsIcon = (
    type: LocationObservation['observation_type']
  ): { icon: keyof typeof Ionicons.glyphMap; color: string; bg: string } => {
    switch (type) {
      case 'confirmed':
      case 'redetected':
        return { icon: 'checkmark-circle', color: COLORS.success, bg: COLORS.successBg };
      case 'moved':
        return { icon: 'swap-horizontal', color: COLORS.primary, bg: COLORS.primaryLight };
      case 'missing_in_scan':
        return { icon: 'alert-circle', color: COLORS.caution, bg: COLORS.cautionBg };
      default:
        return { icon: 'location', color: COLORS.accent, bg: COLORS.accentLight };
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Location History"
        subtitle={objectName}
        onBack={() => navigation.goBack()}
      />

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.content}>
          {/* Temporal Location Intelligence Summary Card */}
          {freshness && (
            <View style={styles.freshCard}>
              <View style={styles.freshTop}>
                <View>
                  <Text style={styles.freshLabel}>LOCATION FRESHNESS SCORE</Text>
                  <Text style={styles.freshScore}>{freshness.score} / 100</Text>
                </View>
                <FreshnessBadge freshness={freshness} />
              </View>

              <View style={styles.factorList}>
                <Text style={styles.factorItem}>
                  • Days since last confirmation: {freshness.factors.days_since_verification}
                </Text>
                <Text style={styles.factorItem}>
                  • Newer photo of storage area exists:{' '}
                  {freshness.factors.newer_location_image_exists ? 'Yes' : 'No'}
                </Text>
                <Text style={styles.factorItem}>
                  • Detected in latest scan:{' '}
                  {freshness.factors.redetected_in_latest_scan ? 'Yes' : 'No'}
                </Text>
                {freshness.factors.reported_moved_by && (
                  <Text style={[styles.factorItem, { color: COLORS.cautionText }]}>
                    • Reported moved by: {freshness.factors.reported_moved_by}
                  </Text>
                )}
              </View>

              <Text style={styles.disclaimer}>{freshness.disclaimer}</Text>

              {canEditInventory && (
                <AppButton
                  title="Confirm Still at Recorded Location"
                  icon="checkmark-circle-outline"
                  size="sm"
                  loading={confirming}
                  onPress={handleConfirmNow}
                  fullWidth
                  style={{ marginTop: SPACING.md }}
                />
              )}
            </View>
          )}

          {/* Observation Timeline */}
          <Text style={styles.timelineTitle}>
            Observation Timeline ({history.length})
          </Text>

          {history.length === 0 ? (
            <EmptyState
              icon="time-outline"
              title="No observations yet"
              message="Location confirmations and shelf scans will appear here chronologically."
            />
          ) : (
            history.map((obs, index) => {
              const meta = getObsIcon(obs.observation_type);
              const isLast = index === history.length - 1;

              return (
                <View key={obs.id} style={styles.timelineRow}>
                  <View style={styles.rail}>
                    <View style={[styles.dot, { backgroundColor: meta.bg }]}>
                      <Ionicons name={meta.icon} size={16} color={meta.color} />
                    </View>
                    {!isLast && <View style={styles.line} />}
                  </View>

                  <View style={styles.obsCard}>
                    <View style={styles.obsTop}>
                      <Text style={styles.obsType}>
                        {getObservationLabel(obs.observation_type)}
                      </Text>
                      <Text style={styles.obsTime}>
                        {formatRelativeTime(obs.observed_at)}
                      </Text>
                    </View>
                    <Text style={styles.obsPath}>{obs.location_path}</Text>
                    {obs.note ? <Text style={styles.obsNote}>{obs.note}</Text> : null}
                    <View style={styles.obsFooter}>
                      <Text style={styles.obsMeta}>
                        By {obs.observed_by_name} · {formatDateTime(obs.observed_at)}
                      </Text>
                      {obs.confidence != null && (
                        <Text style={styles.obsConf}>
                          AI {formatConfidence(obs.confidence)}
                        </Text>
                      )}
                    </View>
                  </View>
                </View>
              );
            })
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
  freshCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.xl,
    ...SHADOWS.sm,
  },
  freshTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: SPACING.md,
  },
  freshLabel: { ...TYPOGRAPHY.micro, color: COLORS.textMuted },
  freshScore: { ...TYPOGRAPHY.h1, color: COLORS.textPrimary, marginTop: 2 },
  factorList: { gap: 4, marginBottom: SPACING.sm },
  factorItem: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  disclaimer: {
    fontSize: 11,
    color: COLORS.textMuted,
    fontStyle: 'italic',
    lineHeight: 16,
  },
  timelineTitle: {
    ...TYPOGRAPHY.h3,
    color: COLORS.textPrimary,
    marginBottom: SPACING.md,
  },
  timelineRow: { flexDirection: 'row', gap: SPACING.md },
  rail: { alignItems: 'center', width: 32 },
  dot: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  line: {
    width: 2,
    flex: 1,
    backgroundColor: COLORS.border,
    marginVertical: 4,
  },
  obsCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
  },
  obsTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  obsType: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  obsTime: { ...TYPOGRAPHY.caption, color: COLORS.textMuted },
  obsPath: { ...TYPOGRAPHY.caption, color: COLORS.primary, fontWeight: '600' },
  obsNote: { ...TYPOGRAPHY.body, color: COLORS.textSecondary, marginTop: 4 },
  obsFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: SPACING.sm,
    paddingTop: SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  obsMeta: { fontSize: 11, color: COLORS.textMuted, flex: 1 },
  obsConf: { fontSize: 11, fontWeight: '700', color: COLORS.accent },
});
