import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import {
  Image,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from 'react-native';
import { AppButton, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'ImagePreview'>;

export const ImagePreviewScreen: React.FC<Props> = ({ navigation, route }) => {
  const { imageUri, purpose, locationId, locationPath } = route.params;
  const { activeHousehold, refreshHouseholds } = useHousehold();
  const { ocrRedactSensitive, useMockApi } = useAppConfig();
  const { showToast } = useToast();

  const [runOcr, setRunOcr] = useState(false);
  const [processing, setProcessing] = useState(false);

  const handleProcess = async () => {
    let targetHousehold = activeHousehold;
    if (!targetHousehold) {
      // Attempt one live refresh in case households were still loading after login
      const fetched = await refreshHouseholds();
      targetHousehold = fetched[0] ?? null;
    }
    if (!targetHousehold) {
      showToast('Please select or create a household first.', 'warning');
      navigation.navigate('HouseholdManagement');
      return;
    }

    setProcessing(true);
    try {
      const api = getApiService();

      if (purpose === 'image_search') {
        const searchRes = await api.searchByImage(targetHousehold.id, imageUri);
        navigation.replace('SearchResults', {
          searchResponse: searchRes,
          referenceImageUri: imageUri,
        });
        return;
      }

      if (purpose === 'compare' && locationId) {
        navigation.navigate('StorageComparison', {
          locationId,
          locationPath,
          newImageUri: imageUri,
        });
        return;
      }

      // Default: YOLO object detection (+ optional EasyOCR for documents/bills)
      const detectionResponse = await api.detectObjectsInImage(imageUri, {
        household_id: targetHousehold.id,
        run_ocr: runOcr,
        redact_sensitive: ocrRedactSensitive,
      });

      navigation.navigate('ObjectDetectionResults', {
        imageUri,
        detectionResponse,
      });
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Image analysis failed.',
        'error'
      );
    } finally {
      setProcessing(false);
    }
  };

  const ctaTitle =
    purpose === 'image_search'
      ? 'Search Visually (CLIP + FAISS)'
      : purpose === 'compare'
        ? 'Run Storage Diff Comparison'
        : 'Detect Objects (YOLO)';

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Image Preview"
        subtitle={
          purpose === 'register'
            ? 'Review photo before AI detection'
            : purpose === 'compare'
              ? locationPath ?? 'Compare Storage'
              : 'Reference image search'
        }
        onBack={() => navigation.goBack()}
        showModeIndicator
      />

      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.imageCard}>
          <Image source={{ uri: imageUri }} style={styles.preview} resizeMode="cover" />
        </View>

        {purpose === 'register' && (
          <View style={styles.optionCard}>
            <View style={styles.optionRow}>
              <View style={styles.optionLeft}>
                <Ionicons name="document-text-outline" size={22} color={COLORS.primary} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.optionTitle}>Extract Document Text (EasyOCR)</Text>
                  <Text style={styles.optionSub}>
                    Enable for bills, warranty cards, or labels. Sensitive numbers are
                    automatically redacted when privacy mode is on.
                  </Text>
                </View>
              </View>
              <Switch
                value={runOcr}
                onValueChange={setRunOcr}
                trackColor={{ false: COLORS.borderStrong, true: COLORS.primarySoft }}
                thumbColor={runOcr ? COLORS.primary : COLORS.surface}
              />
            </View>
          </View>
        )}

        <View style={styles.infoNote}>
          <Ionicons name="sparkles-outline" size={16} color={COLORS.primary} />
          <Text style={styles.infoText}>
            {useMockApi
              ? 'UI Mock Mode: previewing sample bounding box workflow. Connect your FastAPI backend in Settings for live YOLO/CLIP inference.'
              : 'Image will be sent to your FastAPI AI pipeline for real-time model inference.'}
          </Text>
        </View>

        <View style={styles.actions}>
          <AppButton
            title={ctaTitle}
            icon="scan-outline"
            onPress={handleProcess}
            loading={processing}
            fullWidth
            size="lg"
          />

          <View style={styles.secondaryRow}>
            <AppButton
              title="Retake / Choose Another"
              variant="outline"
              icon="refresh-outline"
              onPress={() => navigation.goBack()}
              style={{ flex: 1 }}
            />
            {purpose === 'register' && (
              <AppButton
                title="Skip AI & Enter Manually"
                variant="secondary"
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
                style={{ flex: 1 }}
              />
            )}
          </View>
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 40 },
  imageCard: {
    borderRadius: RADIUS.xl,
    overflow: 'hidden',
    backgroundColor: COLORS.navy,
    height: 320,
    marginBottom: SPACING.lg,
    ...SHADOWS.md,
  },
  preview: {
    width: '100%',
    height: '100%',
  },
  optionCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
  },
  optionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.md,
  },
  optionLeft: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.sm,
    flex: 1,
  },
  optionTitle: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textPrimary,
  },
  optionSub: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    marginTop: 2,
  },
  infoNote: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.sm,
    backgroundColor: COLORS.primaryLight,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.xl,
  },
  infoText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.primaryDark,
    flex: 1,
  },
  actions: {
    gap: SPACING.md,
  },
  secondaryRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
});
