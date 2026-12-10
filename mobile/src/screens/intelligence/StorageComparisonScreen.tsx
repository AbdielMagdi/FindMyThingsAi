import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useEffect, useState } from 'react';
import {
  Image,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, ScreenHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { useImagePicker } from '../../hooks/useImagePicker';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import {
  ChangeConfirmationAction,
  ComparisonItem,
  ComparisonReport,
} from '../../types/api';
import { formatConfidence, formatRelativeTime } from '../../utils/formatters';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'StorageComparison'>;

type UserDecision = ChangeConfirmationAction['action'];

export const StorageComparisonScreen: React.FC<Props> = ({ navigation, route }) => {
  const { activeHousehold, bumpInventoryRevision } = useHousehold();
  const { showToast } = useToast();
  const { pickFromGallery, picking } = useImagePicker();

  const [locationId, setLocationId] = useState<string | undefined>(
    route.params?.locationId
  );
  const [locationPath, setLocationPath] = useState<string | undefined>(
    route.params?.locationPath
  );
  const [newImageUri, setNewImageUri] = useState<string | undefined>(
    route.params?.newImageUri
  );

  const [report, setReport] = useState<ComparisonReport | null>(null);
  const [decisions, setDecisions] = useState<Record<string, UserDecision>>({});
  const [comparing, setComparing] = useState(false);
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    if (route.params?.locationId) {
      setLocationId(route.params.locationId);
      setLocationPath(route.params.locationPath);
    }
    if (route.params?.newImageUri) {
      setNewImageUri(route.params.newImageUri);
    }
  }, [route.params?.locationId, route.params?.locationPath, route.params?.newImageUri]);

  const handleRunComparison = async (uriOverride?: string) => {
    const uri = uriOverride ?? newImageUri;
    if (!activeHousehold || !locationId) {
      showToast('Select a storage location first.', 'warning');
      return;
    }
    if (!uri) {
      showToast('Capture or upload a fresh photo of this location first.', 'warning');
      return;
    }

    setComparing(true);
    try {
      const cmp = await getApiService().compareStorageImage(
        activeHousehold.id,
        locationId,
        uri
      );
      setReport(cmp);

      // Default safe actions: never auto-delete missing objects!
      const defaults: Record<string, UserDecision> = {};
      cmp.items.forEach((item) => {
        if (item.change_type === 'added') defaults[item.temp_id] = 'confirm_add';
        else if (item.change_type === 'missing')
          defaults[item.temp_id] = 'mark_possibly_moved';
        else if (item.change_type === 'possibly_moved')
          defaults[item.temp_id] = 'confirm_moved';
        else defaults[item.temp_id] = 'keep_present';
      });
      setDecisions(defaults);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Comparison failed', 'error');
    } finally {
      setComparing(false);
    }
  };

  useEffect(() => {
    if (locationId && route.params?.newImageUri && !report) {
      handleRunComparison(route.params.newImageUri);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locationId, route.params?.newImageUri]);

  const handlePickPhoto = async () => {
    const picked = await pickFromGallery();
    if (picked) {
      setNewImageUri(picked.uri);
      setReport(null);
    }
  };

  const handleConfirmChanges = async () => {
    if (!report) return;
    setConfirming(true);
    try {
      const actions: ChangeConfirmationAction[] = report.items.map((item) => ({
        temp_id: item.temp_id,
        action: decisions[item.temp_id] ?? 'ignore',
        object_id: item.existing_object?.id,
        object_name: item.detected_label ?? item.existing_object?.name,
        category: item.existing_object?.category ?? 'Other',
        new_location_id: item.suggested_location_id ?? undefined,
      }));

      const res = await getApiService().confirmInventoryChanges({
        comparison_id: report.comparison_id,
        location_id: report.location_id,
        actions,
      });

      bumpInventoryRevision();
      showToast(res.message, 'success');
      navigation.goBack();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Failed to apply confirmed changes',
        'error'
      );
    } finally {
      setConfirming(false);
    }
  };

  const renderDecisionOptions = (item: ComparisonItem) => {
    const current = decisions[item.temp_id];
    const options: Array<{ key: UserDecision; label: string }> =
      item.change_type === 'added'
        ? [
            { key: 'confirm_add', label: 'Add Object' },
            { key: 'ignore', label: 'Ignore' },
          ]
        : item.change_type === 'missing'
          ? [
              { key: 'mark_possibly_moved', label: 'Possibly Moved' },
              { key: 'keep_present', label: 'Still Here' },
              { key: 'archive', label: 'Archive' },
            ]
          : item.change_type === 'possibly_moved'
            ? [
                { key: 'confirm_moved', label: 'Confirm Moved' },
                { key: 'keep_present', label: 'Still Here' },
                { key: 'ignore', label: 'Ignore' },
              ]
            : [
                { key: 'keep_present', label: 'Confirm Verified' },
                { key: 'ignore', label: 'Skip' },
              ];

    return (
      <View style={styles.optionRow}>
        {options.map((opt) => {
          const active = current === opt.key;
          return (
            <TouchableOpacity
              key={opt.key}
              onPress={() =>
                setDecisions((prev) => ({ ...prev, [item.temp_id]: opt.key }))
              }
              style={[styles.optChip, active && styles.optChipActive]}
            >
              <Text style={[styles.optText, active && styles.optTextActive]}>
                {opt.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>
    );
  };

  const getBadgeStyle = (type: ComparisonItem['change_type']) => {
    switch (type) {
      case 'added':
        return { bg: COLORS.successBg, text: COLORS.successText, label: 'POSSIBLE NEW ITEM' };
      case 'missing':
        return { bg: COLORS.cautionBg, text: COLORS.cautionText, label: 'MISSING IN SCAN' };
      case 'possibly_moved':
        return { bg: COLORS.infoBg, text: COLORS.infoText, label: 'POSSIBLY MOVED' };
      default:
        return { bg: COLORS.surfaceSubtle, text: COLORS.textSecondary, label: 'RE-DETECTED' };
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Visual Change Detection"
        subtitle="Compare a fresh shelf scan against previous inventory"
        onBack={() => navigation.goBack()}
        showModeIndicator
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Step 1: Select Location */}
        <Text style={styles.stepTitle}>1. Target Storage Location</Text>
        <TouchableOpacity
          style={styles.selectorCard}
          onPress={() =>
            navigation.navigate('LocationSelection', {
              mode: 'select',
              selectedLocationId: locationId,
              returnTo: 'StorageComparison',
            })
          }
        >
          <Ionicons name="layers-outline" size={20} color={COLORS.primary} />
          <View style={{ flex: 1 }}>
            <Text style={styles.selectorText}>
              {locationPath || 'Choose a Cupboard, Shelf or Drawer'}
            </Text>
            <Text style={styles.selectorHint}>Tap to select storage area to re-scan</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
        </TouchableOpacity>

        {/* Step 2: Capture / Upload New Scan */}
        <Text style={styles.stepTitle}>2. New Storage Photograph</Text>
        <View style={styles.photoActions}>
          <AppButton
            title="Capture New Scan"
            icon="camera-outline"
            variant="outline"
            onPress={() =>
              navigation.navigate('CameraCapture', {
                purpose: 'compare',
                locationId,
                locationPath,
              })
            }
            disabled={!locationId}
            style={{ flex: 1 }}
          />
          <AppButton
            title="Upload Photo"
            icon="images-outline"
            variant="secondary"
            loading={picking}
            onPress={handlePickPhoto}
            disabled={!locationId}
            style={{ flex: 1 }}
          />
        </View>

        {newImageUri && !report && (
          <View style={styles.readyCard}>
            <Image source={{ uri: newImageUri }} style={styles.singlePreview} />
            <AppButton
              title="Compare With Previous Inventory"
              icon="git-compare-outline"
              loading={comparing}
              onPress={() => handleRunComparison()}
              fullWidth
            />
          </View>
        )}

        {/* Step 3: Comparison Report */}
        {report && (
          <View style={styles.reportWrap}>
            <Text style={styles.stepTitle}>3. Comparison Report</Text>

            {/* Side-by-side Previous vs New scan */}
            <View style={styles.sideBySide}>
              <View style={styles.compareImgCol}>
                <Text style={styles.imgCaption}>
                  Previous Scan{' '}
                  {report.previous_scan_at
                    ? `(${formatRelativeTime(report.previous_scan_at)})`
                    : ''}
                </Text>
                {report.previous_image_url ? (
                  <Image
                    source={{ uri: report.previous_image_url }}
                    style={styles.compareImg}
                  />
                ) : (
                  <View style={styles.noPrevImg}>
                    <Ionicons name="image-outline" size={26} color={COLORS.textMuted} />
                    <Text style={styles.noPrevText}>No prior photo</Text>
                  </View>
                )}
              </View>

              <View style={styles.compareImgCol}>
                <Text style={styles.imgCaption}>New Scan (Just now)</Text>
                <Image source={{ uri: report.new_image_url }} style={styles.compareImg} />
              </View>
            </View>

            {/* Summary Metrics */}
            <View style={styles.summaryRow}>
              <View style={[styles.sumBox, { backgroundColor: COLORS.successBg }]}>
                <Text style={[styles.sumNum, { color: COLORS.successText }]}>
                  +{report.summary.added_count}
                </Text>
                <Text style={styles.sumLbl}>New</Text>
              </View>
              <View style={[styles.sumBox, { backgroundColor: COLORS.cautionBg }]}>
                <Text style={[styles.sumNum, { color: COLORS.cautionText }]}>
                  {report.summary.missing_count}
                </Text>
                <Text style={styles.sumLbl}>Missing</Text>
              </View>
              <View style={[styles.sumBox, { backgroundColor: COLORS.infoBg }]}>
                <Text style={[styles.sumNum, { color: COLORS.infoText }]}>
                  {report.summary.moved_count}
                </Text>
                <Text style={styles.sumLbl}>Moved</Text>
              </View>
              <View style={[styles.sumBox, { backgroundColor: COLORS.surfaceSubtle }]}>
                <Text style={[styles.sumNum, { color: COLORS.textPrimary }]}>
                  {report.summary.unchanged_count}
                </Text>
                <Text style={styles.sumLbl}>Verified</Text>
              </View>
            </View>

            <View style={styles.safetyBanner}>
              <Ionicons name="shield-checkmark-outline" size={16} color={COLORS.primary} />
              <Text style={styles.safetyText}>
                Missing objects are never deleted automatically. Review and confirm each
                detected change below.
              </Text>
            </View>

            {report.items.map((item) => {
              const badge = getBadgeStyle(item.change_type);
              return (
                <View key={item.temp_id} style={styles.diffCard}>
                  <View style={styles.diffTop}>
                    <View style={[styles.diffBadge, { backgroundColor: badge.bg }]}>
                      <Text style={[styles.diffBadgeText, { color: badge.text }]}>
                        {badge.label}
                      </Text>
                    </View>
                    {item.confidence != null && (
                      <Text style={styles.diffConf}>
                        {formatConfidence(item.confidence)}
                      </Text>
                    )}
                  </View>

                  <Text style={styles.diffName}>
                    {item.existing_object?.name || item.detected_label || 'Detected Item'}
                  </Text>
                  <Text style={styles.diffNote}>{item.note}</Text>
                  {item.suggested_location_path && (
                    <Text style={styles.diffMoveTarget}>
                      Suggested location: {item.suggested_location_path}
                    </Text>
                  )}

                  {renderDecisionOptions(item)}
                </View>
              );
            })}

            <AppButton
              title="Confirm & Apply Changes to Inventory"
              icon="checkmark-done-outline"
              loading={confirming}
              onPress={handleConfirmChanges}
              fullWidth
              size="lg"
              style={{ marginTop: SPACING.sm }}
            />
          </View>
        )}
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 48 },
  stepTitle: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    color: COLORS.textSecondary,
    textTransform: 'uppercase',
    marginBottom: SPACING.sm,
    marginTop: SPACING.sm,
  },
  selectorCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
  },
  selectorText: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  selectorHint: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  photoActions: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  readyCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: SPACING.md,
  },
  singlePreview: { width: '100%', height: 210, borderRadius: RADIUS.md },
  reportWrap: { marginTop: SPACING.md },
  sideBySide: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  compareImgCol: { flex: 1, gap: 4 },
  imgCaption: { fontSize: 11, fontWeight: '600', color: COLORS.textSecondary },
  compareImg: { width: '100%', height: 128, borderRadius: RADIUS.md },
  noPrevImg: {
    width: '100%',
    height: 128,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.surfaceSubtle,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  noPrevText: { fontSize: 11, color: COLORS.textMuted },
  summaryRow: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  sumBox: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: RADIUS.md,
    alignItems: 'center',
  },
  sumNum: { ...TYPOGRAPHY.h2 },
  sumLbl: { fontSize: 11, fontWeight: '600', color: COLORS.textSecondary },
  safetyBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.primaryLight,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.md,
  },
  safetyText: { ...TYPOGRAPHY.caption, color: COLORS.primaryDark, flex: 1 },
  diffCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
    ...SHADOWS.sm,
  },
  diffTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },
  diffBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.full,
  },
  diffBadgeText: { fontSize: 10, fontWeight: '700' },
  diffConf: { ...TYPOGRAPHY.caption, color: COLORS.textMuted },
  diffName: { ...TYPOGRAPHY.h3, color: COLORS.textPrimary },
  diffNote: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 3 },
  diffMoveTarget: {
    ...TYPOGRAPHY.caption,
    color: COLORS.primary,
    fontWeight: '600',
    marginTop: 4,
  },
  optionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: SPACING.md,
  },
  optChip: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.surfaceSubtle,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  optChipActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  optText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  optTextActive: { color: COLORS.white },
});
