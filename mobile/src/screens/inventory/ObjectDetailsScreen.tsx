import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Image,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import {
  AppButton,
  AppInput,
  EmptyState,
  FreshnessBadge,
  ScreenHeader,
  SectionHeader,
} from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { InventoryObject, ObjectAssociation } from '../../types/api';
import { formatDateTime, formatRelativeTime } from '../../utils/formatters';
import { getFreshnessMeta } from '../../utils/freshness';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'ObjectDetails'>;

export const ObjectDetailsScreen: React.FC<Props> = ({ navigation, route }) => {
  const { objectId } = route.params;
  const { canEditInventory, bumpInventoryRevision } = useHousehold();
  const { showToast } = useToast();

  const [item, setItem] = useState<InventoryObject | null>(null);
  const [recommendations, setRecommendations] = useState<ObjectAssociation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Edit modal
  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editColor, setEditColor] = useState('');
  const [editBrand, setEditBrand] = useState('');

  const loadDetails = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const api = getApiService();
      const [obj, recs] = await Promise.all([
        api.getObjectDetails(objectId),
        api.getRecommendationsForObject(objectId).catch(() => []),
      ]);
      setItem(obj);
      setRecommendations(recs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load object details.');
    } finally {
      setLoading(false);
    }
  }, [objectId]);

  useFocusEffect(
    useCallback(() => {
      loadDetails();
    }, [loadDetails])
  );

  const handleVerifyHere = async () => {
    if (!item) return;
    setBusy(true);
    try {
      const updated = await getApiService().verifyObjectLocation(
        item.id,
        'Confirmed present by user.'
      );
      setItem(updated);
      bumpInventoryRevision();
      showToast('Location confirmed & history updated', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Verification failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleMarkPossiblyMoved = async () => {
    if (!item) return;
    setBusy(true);
    try {
      const updated = await getApiService().reportObjectMoved(
        item.id,
        'Household member reported item may have been moved.'
      );
      setItem(updated);
      bumpInventoryRevision();
      showToast('Marked as Possibly Moved', 'warning');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const openEditModal = () => {
    if (!item) return;
    setEditName(item.name);
    setEditDesc(item.description ?? '');
    setEditColor(item.color ?? '');
    setEditBrand(item.brand ?? '');
    setEditOpen(true);
  };

  const handleSaveEdit = async () => {
    if (!item || !editName.trim()) {
      showToast('Object name cannot be empty.', 'warning');
      return;
    }
    setBusy(true);
    try {
      const updated = await getApiService().updateObject(item.id, {
        name: editName.trim(),
        description: editDesc.trim(),
        color: editColor.trim(),
        brand: editBrand.trim(),
      });
      setItem(updated);
      setEditOpen(false);
      bumpInventoryRevision();
      showToast('Object updated', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Save failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleArchive = () => {
    if (!item) return;
    Alert.alert(
      'Archive Object',
      `Archive "${item.name}"? It will be hidden from active inventory while preserving history.`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Archive',
          style: 'destructive',
          onPress: async () => {
            try {
              await getApiService().archiveObject(item.id);
              bumpInventoryRevision();
              showToast('Object archived', 'info');
              navigation.goBack();
            } catch (err) {
              showToast(err instanceof Error ? err.message : 'Archive failed', 'error');
            }
          },
        },
      ]
    );
  };

  if (loading) {
    return (
      <View style={styles.screen}>
        <ScreenHeader title="Object Details" onBack={() => navigation.goBack()} />
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      </View>
    );
  }

  if (error || !item) {
    return (
      <View style={styles.screen}>
        <ScreenHeader title="Object Details" onBack={() => navigation.goBack()} />
        <EmptyState
          icon="alert-circle-outline"
          title="Could not load item"
          message={error || 'Item not found.'}
          actionLabel="Retry"
          onAction={loadDetails}
          variant="error"
        />
      </View>
    );
  }

  const freshMeta = getFreshnessMeta(item.freshness.status);

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title={item.name}
        subtitle={item.category}
        onBack={() => navigation.goBack()}
        rightIcon={canEditInventory ? 'create-outline' : undefined}
        rightLabel={canEditInventory ? 'Edit' : undefined}
        onRightPress={canEditInventory ? openEditModal : undefined}
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Hero Image */}
        <View style={styles.heroImgWrap}>
          {item.primary_image_url ? (
            <Image
              source={{ uri: item.primary_image_url }}
              style={styles.heroImg}
              resizeMode="cover"
            />
          ) : (
            <View style={styles.heroPlaceholder}>
              <Ionicons
                name={item.is_document ? 'document-text-outline' : 'cube-outline'}
                size={54}
                color={COLORS.primary}
              />
            </View>
          )}
        </View>

        {/* Last Recorded Location + Temporal Freshness Card */}
        <View style={styles.card}>
          <View style={styles.cardTop}>
            <Text style={styles.cardLabel}>LAST RECORDED LOCATION</Text>
            <FreshnessBadge freshness={item.freshness} showScore />
          </View>

          <View style={styles.locRow}>
            <Ionicons name="location" size={20} color={COLORS.primary} />
            <Text style={styles.locPath}>{item.location_path}</Text>
          </View>

          <Text style={styles.verifiedMeta}>
            Last verified {formatRelativeTime(item.last_verified_at)} ({formatDateTime(item.last_verified_at)})
          </Text>

          {/* Honest Freshness Factors */}
          <View style={[styles.freshBox, { backgroundColor: freshMeta.bgColor }]}>
            <Text style={[styles.freshGuidance, { color: freshMeta.textColor }]}>
              {freshMeta.guidance}
            </Text>
            <Text style={styles.disclaimer}>{item.freshness.disclaimer}</Text>
          </View>

          {canEditInventory && (
            <View style={styles.btnGrid}>
              <AppButton
                title="Confirm Still Here"
                icon="checkmark-circle-outline"
                onPress={handleVerifyHere}
                loading={busy}
                size="sm"
                style={{ flex: 1 }}
              />
              <AppButton
                title="Move Location"
                icon="swap-horizontal-outline"
                variant="outline"
                size="sm"
                onPress={() =>
                  navigation.navigate('LocationSelection', {
                    mode: 'select',
                    selectedLocationId: item.location_id,
                    returnTo: 'ObjectDetails',
                    objectIdToMove: item.id,
                  })
                }
                style={{ flex: 1 }}
              />
            </View>
          )}

          <View style={styles.linkRow}>
            <TouchableOpacity
              onPress={() =>
                navigation.navigate('LocationHistory', {
                  objectId: item.id,
                  objectName: item.name,
                })
              }
              style={styles.inlineLink}
            >
              <Ionicons name="time-outline" size={16} color={COLORS.primary} />
              <Text style={styles.inlineLinkText}>Location History</Text>
            </TouchableOpacity>

            <TouchableOpacity
              onPress={() =>
                navigation.navigate('StorageComparison', {
                  locationId: item.location_id,
                  locationPath: item.location_path,
                })
              }
              style={styles.inlineLink}
            >
              <Ionicons name="git-compare-outline" size={16} color={COLORS.accent} />
              <Text style={[styles.inlineLinkText, { color: COLORS.accent }]}>
                Compare Shelf
              </Text>
            </TouchableOpacity>

            {canEditInventory && (
              <TouchableOpacity
                onPress={handleMarkPossiblyMoved}
                style={styles.inlineLink}
              >
                <Ionicons name="alert-circle-outline" size={16} color={COLORS.caution} />
                <Text style={[styles.inlineLinkText, { color: COLORS.caution }]}>
                  Report Moved
                </Text>
              </TouchableOpacity>
            )}
          </View>
        </View>

        {/* Object Metadata */}
        <View style={styles.card}>
          <Text style={styles.cardLabel}>DETAILS</Text>
          {item.description ? (
            <Text style={styles.desc}>{item.description}</Text>
          ) : null}

          <View style={styles.metaGrid}>
            <View style={styles.metaCell}>
              <Text style={styles.metaKey}>Category</Text>
              <Text style={styles.metaVal}>{item.category}</Text>
            </View>
            <View style={styles.metaCell}>
              <Text style={styles.metaKey}>Color</Text>
              <Text style={styles.metaVal}>{item.color || '—'}</Text>
            </View>
            <View style={styles.metaCell}>
              <Text style={styles.metaKey}>Brand</Text>
              <Text style={styles.metaVal}>{item.brand || '—'}</Text>
            </View>
            <View style={styles.metaCell}>
              <Text style={styles.metaKey}>Quantity</Text>
              <Text style={styles.metaVal}>{item.quantity}</Text>
            </View>
          </View>

          {item.tags.length > 0 && (
            <View style={styles.tagsWrap}>
              {item.tags.map((t) => (
                <View key={t} style={styles.tagPill}>
                  <Text style={styles.tagText}>#{t}</Text>
                </View>
              ))}
            </View>
          )}
        </View>

        {/* OCR Document Text (Module 8) */}
        {item.is_document && item.ocr_extracted_text && (
          <View style={styles.card}>
            <View style={styles.cardTop}>
              <Text style={styles.cardLabel}>EXTRACTED DOCUMENT TEXT (EASYOCR)</Text>
              {item.ocr_redacted && (
                <View style={styles.redactedPill}>
                  <Ionicons name="shield-checkmark" size={12} color={COLORS.successText} />
                  <Text style={styles.redactedText}>Sensitive Redacted</Text>
                </View>
              )}
            </View>
            <View style={styles.ocrBox}>
              <Text style={styles.ocrText}>{item.ocr_extracted_text}</Text>
            </View>
          </View>
        )}

        {/* Evidence-based Related Object Recommendations (Module 7) */}
        {recommendations.length > 0 && (
          <View style={{ marginTop: SPACING.sm }}>
            <SectionHeader
              title="Frequently Kept or Searched With"
              actionLabel="See All"
              onAction={() =>
                navigation.navigate('Recommendations', {
                  objectId: item.id,
                  objectName: item.name,
                })
              }
            />
            {recommendations.slice(0, 3).map((rec) => (
              <TouchableOpacity
                key={rec.id}
                onPress={() =>
                  navigation.push('ObjectDetails', {
                    objectId: rec.related_object.id,
                  })
                }
                style={styles.recRow}
              >
                <View style={styles.recIcon}>
                  <Ionicons name="link-outline" size={18} color={COLORS.primary} />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.recName}>{rec.related_object.name}</Text>
                  <Text style={styles.recLoc} numberOfLines={1}>
                    {rec.related_object.location_path}
                  </Text>
                  <Text style={styles.recReason}>{rec.reason}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
              </TouchableOpacity>
            ))}
          </View>
        )}

        {canEditInventory && (
          <AppButton
            title="Archive Object"
            icon="archive-outline"
            variant="outline"
            onPress={handleArchive}
            fullWidth
            style={{ marginTop: SPACING.lg }}
          />
        )}
      </ScrollView>

      {/* Edit Modal */}
      <Modal visible={editOpen} transparent animationType="fade">
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Edit Object Details</Text>
            <AppInput label="Name *" value={editName} onChangeText={setEditName} />
            <AppInput label="Color" value={editColor} onChangeText={setEditColor} />
            <AppInput label="Brand" value={editBrand} onChangeText={setEditBrand} />
            <AppInput
              label="Notes"
              multiline
              value={editDesc}
              onChangeText={setEditDesc}
            />
            <View style={styles.modalBtns}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setEditOpen(false)}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Save"
                onPress={handleSaveEdit}
                loading={busy}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  content: { padding: SPACING.lg, paddingBottom: 48 },
  heroImgWrap: {
    height: 230,
    borderRadius: RADIUS.xl,
    overflow: 'hidden',
    backgroundColor: COLORS.primaryLight,
    marginBottom: SPACING.lg,
    ...SHADOWS.sm,
  },
  heroImg: { width: '100%', height: '100%' },
  heroPlaceholder: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
    ...SHADOWS.sm,
  },
  cardTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: SPACING.sm,
    gap: SPACING.sm,
  },
  cardLabel: {
    ...TYPOGRAPHY.micro,
    color: COLORS.textMuted,
    letterSpacing: 0.6,
  },
  locRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 4,
  },
  locPath: {
    ...TYPOGRAPHY.h3,
    color: COLORS.textPrimary,
    flex: 1,
  },
  verifiedMeta: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    marginBottom: SPACING.md,
  },
  freshBox: {
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.md,
    gap: 4,
  },
  freshGuidance: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  disclaimer: {
    fontSize: 11,
    color: COLORS.textSecondary,
    lineHeight: 15,
  },
  btnGrid: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  linkRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  inlineLink: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  inlineLinkText: { ...TYPOGRAPHY.caption, fontWeight: '700', color: COLORS.primary },
  desc: {
    ...TYPOGRAPHY.body,
    color: COLORS.textPrimary,
    marginBottom: SPACING.md,
  },
  metaGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.md },
  metaCell: { width: '45%' },
  metaKey: { ...TYPOGRAPHY.micro, color: COLORS.textMuted },
  metaVal: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary, marginTop: 2 },
  tagsWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: SPACING.md,
  },
  tagPill: {
    backgroundColor: COLORS.surfaceSubtle,
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADIUS.full,
  },
  tagText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  redactedPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.successBg,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.full,
  },
  redactedText: { fontSize: 10, fontWeight: '700', color: COLORS.successText },
  ocrBox: {
    backgroundColor: COLORS.background,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  ocrText: {
    fontSize: 12.5,
    color: COLORS.textPrimary,
    lineHeight: 19,
  },
  recRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.sm,
  },
  recIcon: {
    width: 36,
    height: 36,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  recName: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  recLoc: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  recReason: { fontSize: 11, color: COLORS.primary, marginTop: 2 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: COLORS.overlay,
    justifyContent: 'center',
    alignItems: 'center',
    padding: SPACING.xl,
  },
  modalCard: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.xl,
  },
  modalTitle: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary, marginBottom: SPACING.md },
  modalBtns: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.sm },
});
