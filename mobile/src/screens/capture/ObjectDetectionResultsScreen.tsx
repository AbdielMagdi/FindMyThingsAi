import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useMemo, useState } from 'react';
import {
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, BoundingBoxOverlay, ScreenHeader } from '../../components';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList, DraftObjectItem } from '../../navigation/types';
import { OBJECT_CATEGORIES } from '../../types/api';
import { formatConfidence } from '../../utils/formatters';
import { BBOX_PALETTE, COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'ObjectDetectionResults'>;

export const ObjectDetectionResultsScreen: React.FC<Props> = ({
  navigation,
  route,
}) => {
  const { imageUri, detectionResponse } = route.params;
  const { showToast } = useToast();

  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>(() => {
    const init: Record<string, boolean> = {};
    detectionResponse.detections.forEach((d) => {
      init[d.detection_id] = true;
    });
    return init;
  });

  const [renamedLabels, setRenamedLabels] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    detectionResponse.detections.forEach((d) => {
      init[d.detection_id] = d.label;
    });
    return init;
  });

  const [categories, setCategories] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    detectionResponse.detections.forEach((d) => {
      init[d.detection_id] = d.category || 'Other';
    });
    return init;
  });

  const selectedCount = useMemo(
    () =>
      detectionResponse.detections.filter((d) => selectedIds[d.detection_id] !== false)
        .length,
    [detectionResponse.detections, selectedIds]
  );

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => ({ ...prev, [id]: prev[id] === false }));
  };

  const cycleCategory = (id: string) => {
    const current = categories[id] || 'Other';
    const idx = OBJECT_CATEGORIES.indexOf(current as (typeof OBJECT_CATEGORIES)[number]);
    const next = OBJECT_CATEGORIES[(idx + 1) % OBJECT_CATEGORIES.length];
    setCategories((prev) => ({ ...prev, [id]: next }));
  };

  const handleProceed = () => {
    const chosen: DraftObjectItem[] = detectionResponse.detections
      .filter((d) => selectedIds[d.detection_id] !== false)
      .map((d) => ({
        tempId: d.detection_id,
        name: (renamedLabels[d.detection_id] || d.label).trim(),
        category: categories[d.detection_id] || d.category || 'Other',
        confidence: d.confidence,
        bbox: d.bbox,
        isDocument: Boolean(detectionResponse.ocr_preview),
        ocrText: detectionResponse.ocr_preview?.extracted_text,
      }));

    if (chosen.length === 0) {
      showToast('Select at least one object or register manually.', 'warning');
      return;
    }

    navigation.navigate('ObjectConfirmation', {
      imageUri: detectionResponse.uploaded_image_url || imageUri,
      draftItems: chosen,
      isManual: false,
      ocrPreview: detectionResponse.ocr_preview ?? null,
    });
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Detected Objects"
        subtitle={`${detectionResponse.detections.length} found · ${detectionResponse.inference_time_ms}ms`}
        onBack={() => navigation.goBack()}
      />

      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.modelMeta}>
          <Ionicons name="hardware-chip-outline" size={14} color={COLORS.primary} />
          <Text style={styles.modelMetaText} numberOfLines={1}>
            Model: {detectionResponse.model_name}
          </Text>
        </View>

        <BoundingBoxOverlay
          imageUri={imageUri}
          detections={detectionResponse.detections}
          selectedIds={selectedIds}
          renamedLabels={renamedLabels}
          onToggleSelect={toggleSelect}
          height={270}
        />

        <Text style={styles.hint}>
          Tap any bounding box or card to include/ignore. Rename any label before
          confirming its storage location.
        </Text>

        {detectionResponse.ocr_preview && (
          <View style={styles.ocrCard}>
            <View style={styles.ocrHeader}>
              <Ionicons name="document-text-outline" size={16} color={COLORS.accent} />
              <Text style={styles.ocrTitle}>
                EasyOCR Text Preview ({formatConfidence(detectionResponse.ocr_preview.confidence)})
              </Text>
            </View>
            <Text style={styles.ocrBody}>
              {detectionResponse.ocr_preview.extracted_text}
            </Text>
            {detectionResponse.ocr_preview.redacted_sensitive_fields.length > 0 && (
              <Text style={styles.ocrPrivacy}>
                Redacted: {detectionResponse.ocr_preview.redacted_sensitive_fields.join(', ')}
              </Text>
            )}
          </View>
        )}

        {detectionResponse.detections.map((det, idx) => {
          const isSelected = selectedIds[det.detection_id] !== false;
          const color = BBOX_PALETTE[idx % BBOX_PALETTE.length];

          return (
            <View
              key={det.detection_id}
              style={[styles.detCard, !isSelected && styles.detCardIgnored]}
            >
              <View style={styles.detTop}>
                <TouchableOpacity
                  onPress={() => toggleSelect(det.detection_id)}
                  style={styles.checkRow}
                >
                  <Ionicons
                    name={isSelected ? 'checkbox' : 'square-outline'}
                    size={22}
                    color={isSelected ? color : COLORS.textMuted}
                  />
                  <View style={[styles.colorDot, { backgroundColor: color }]} />
                  <Text style={styles.confText}>
                    Confidence {formatConfidence(det.confidence)}
                  </Text>
                </TouchableOpacity>

                <TouchableOpacity onPress={() => toggleSelect(det.detection_id)}>
                  <Text style={styles.ignoreText}>
                    {isSelected ? 'Ignore' : 'Include'}
                  </Text>
                </TouchableOpacity>
              </View>

              <TextInput
                value={renamedLabels[det.detection_id]}
                onChangeText={(val) =>
                  setRenamedLabels((prev) => ({ ...prev, [det.detection_id]: val }))
                }
                placeholder="Object name"
                editable={isSelected}
                style={styles.renameInput}
              />

              <TouchableOpacity
                disabled={!isSelected}
                onPress={() => cycleCategory(det.detection_id)}
                style={styles.catChip}
              >
                <Ionicons name="pricetag-outline" size={13} color={COLORS.primary} />
                <Text style={styles.catText}>
                  Category: {categories[det.detection_id]} (tap to change)
                </Text>
              </TouchableOpacity>
            </View>
          );
        })}

        <View style={styles.footerBtns}>
          <AppButton
            title={`Confirm ${selectedCount} Object${selectedCount === 1 ? '' : 's'} & Pick Location`}
            icon="arrow-forward"
            onPress={handleProceed}
            fullWidth
            size="lg"
          />
          <AppButton
            title="Add Another Item Manually"
            variant="outline"
            icon="add"
            onPress={() =>
              navigation.navigate('ObjectConfirmation', {
                imageUri,
                isManual: true,
                draftItems: [
                  {
                    tempId: `manual-${Date.now()}`,
                    name: '',
                    category: 'Other',
                  },
                ],
              })
            }
            fullWidth
          />
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 44 },
  modelMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: SPACING.sm,
  },
  modelMetaText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    flex: 1,
  },
  hint: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    marginTop: SPACING.sm,
    marginBottom: SPACING.md,
  },
  ocrCard: {
    backgroundColor: COLORS.infoBg,
    borderRadius: RADIUS.md,
    padding: SPACING.md,
    marginBottom: SPACING.md,
    borderWidth: 1,
    borderColor: '#BFDBFE',
  },
  ocrHeader: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  ocrTitle: { ...TYPOGRAPHY.caption, fontWeight: '700', color: COLORS.infoText },
  ocrBody: { fontSize: 12, color: COLORS.textPrimary, lineHeight: 18 },
  ocrPrivacy: { fontSize: 11, color: COLORS.successText, marginTop: 6, fontWeight: '600' },
  detCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
    gap: SPACING.sm,
  },
  detCardIgnored: {
    opacity: 0.55,
    backgroundColor: COLORS.surfaceSubtle,
  },
  detTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  checkRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  colorDot: { width: 10, height: 10, borderRadius: 5 },
  confText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, fontWeight: '600' },
  ignoreText: { ...TYPOGRAPHY.caption, color: COLORS.primary, fontWeight: '700' },
  renameInput: {
    backgroundColor: COLORS.background,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: RADIUS.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: 10,
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textPrimary,
  },
  catChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    alignSelf: 'flex-start',
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.full,
  },
  catText: { ...TYPOGRAPHY.caption, color: COLORS.primary },
  footerBtns: { gap: SPACING.sm, marginTop: SPACING.sm },
});
