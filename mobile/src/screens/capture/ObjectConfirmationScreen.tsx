import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useEffect, useState } from 'react';
import {
  Image,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, AppInput, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { useImagePicker } from '../../hooks/useImagePicker';
import { AppStackParamList, DraftObjectItem } from '../../navigation/types';
import { getApiService } from '../../services';
import { OBJECT_CATEGORIES, RegisterObjectRequest } from '../../types/api';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'ObjectConfirmation'>;

export const ObjectConfirmationScreen: React.FC<Props> = ({ navigation, route }) => {
  const { activeHousehold, bumpInventoryRevision } = useHousehold();
  const { ocrRedactSensitive } = useAppConfig();
  const { showToast } = useToast();
  const { pickFromGallery } = useImagePicker();

  const [imageUri, setImageUri] = useState<string | undefined>(route.params.imageUri);
  const [items, setItems] = useState<DraftObjectItem[]>(route.params.draftItems);
  const [selectedLocationId, setSelectedLocationId] = useState<string | undefined>(
    route.params.selectedLocationId
  );
  const [selectedLocationPath, setSelectedLocationPath] = useState<string | undefined>(
    route.params.selectedLocationPath
  );

  // Manual / Single item extended fields
  const [description, setDescription] = useState('');
  const [color, setColor] = useState('');
  const [brand, setBrand] = useState('');
  const [tagsText, setTagsText] = useState('');
  const [isDocument, setIsDocument] = useState(
    Boolean(route.params.ocrPreview || route.params.draftItems[0]?.isDocument)
  );
  const [ocrText, setOcrText] = useState(
    route.params.ocrPreview?.extracted_text ?? route.params.draftItems[0]?.ocrText ?? ''
  );
  const [storeOcrText, setStoreOcrText] = useState(true);
  const [extractingOcr, setExtractingOcr] = useState(false);
  const [saving, setSaving] = useState(false);

  // Sync updated location when returning from LocationSelection
  useEffect(() => {
    if (route.params.selectedLocationId) {
      setSelectedLocationId(route.params.selectedLocationId);
      setSelectedLocationPath(route.params.selectedLocationPath);
    }
  }, [route.params.selectedLocationId, route.params.selectedLocationPath]);

  const updateItem = (idx: number, patch: Partial<DraftObjectItem>) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  const handleAttachPhoto = async () => {
    const picked = await pickFromGallery();
    if (picked) setImageUri(picked.uri);
  };

  const handleRunOcr = async () => {
    if (!imageUri) {
      showToast('Attach a photo of the document first to run EasyOCR.', 'warning');
      return;
    }
    setExtractingOcr(true);
    try {
      const res = await getApiService().extractOcrFromImage(imageUri, {
        redact_sensitive: ocrRedactSensitive,
      });
      setIsDocument(true);
      setOcrText(res.extracted_text);
      showToast('Extracted text with EasyOCR', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'OCR failed', 'error');
    } finally {
      setExtractingOcr(false);
    }
  };

  const handlePickLocation = () => {
    navigation.navigate('LocationSelection', {
      mode: 'select',
      selectedLocationId,
      returnTo: 'ObjectConfirmation',
      draftPayload: {
        imageUri,
        draftItems: items,
        isManual: route.params.isManual,
      },
    });
  };

  const handleSave = async () => {
    if (!activeHousehold) {
      showToast('No active household selected.', 'error');
      return;
    }
    if (!selectedLocationId) {
      showToast('Please confirm a storage location before saving.', 'warning');
      handlePickLocation();
      return;
    }

    const emptyName = items.find((i) => !i.name.trim());
    if (emptyName) {
      showToast('Please enter a name for every item.', 'warning');
      return;
    }

    setSaving(true);
    try {
      const tags = tagsText
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);

      const payloads: RegisterObjectRequest[] = items.map((it) => ({
        household_id: activeHousehold.id,
        location_id: selectedLocationId,
        name: it.name.trim(),
        category: it.category || 'Other',
        description: description.trim() || it.description,
        color: color.trim() || it.color,
        brand: brand.trim() || it.brand,
        tags,
        image_uri: imageUri && !imageUri.startsWith('http') ? imageUri : null,
        image_url: imageUri && imageUri.startsWith('http') ? imageUri : null,
        bbox: it.bbox ?? null,
        detection_confidence: it.confidence,
        is_document: isDocument,
        ocr_extracted_text: isDocument && storeOcrText ? ocrText : null,
        store_ocr_text: isDocument && storeOcrText,
      }));

      await getApiService().registerObjectsBatch(payloads);
      bumpInventoryRevision();
      showToast(
        `Saved ${payloads.length} item${payloads.length > 1 ? 's' : ''} with confirmed location!`,
        'success'
      );
      navigation.navigate('MainTabs');
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Failed to save object(s).',
        'error'
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title={route.params.isManual ? 'Register Object' : 'Confirm & Save Objects'}
        subtitle={`${items.length} item${items.length === 1 ? '' : 's'} ready`}
        onBack={() => navigation.goBack()}
      />

      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        {/* Photo Banner / Attachment */}
        <View style={styles.photoRow}>
          {imageUri ? (
            <Image source={{ uri: imageUri }} style={styles.thumb} />
          ) : (
            <View style={styles.thumbPlaceholder}>
              <Ionicons name="image-outline" size={28} color={COLORS.primary} />
            </View>
          )}
          <View style={{ flex: 1, gap: 6 }}>
            <Text style={styles.photoTitle}>
              {imageUri ? 'Reference Image Attached' : 'No Photo Attached'}
            </Text>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <AppButton
                title={imageUri ? 'Change Photo' : 'Attach Photo'}
                size="sm"
                variant="outline"
                icon="images-outline"
                onPress={handleAttachPhoto}
              />
              {imageUri && (
                <AppButton
                  title="Run OCR"
                  size="sm"
                  variant="secondary"
                  icon="document-text-outline"
                  loading={extractingOcr}
                  onPress={handleRunOcr}
                />
              )}
            </View>
          </View>
        </View>

        {/* Required Storage Location Confirmation */}
        <Text style={styles.sectionLabel}>Confirmed Storage Location *</Text>
        <TouchableOpacity onPress={handlePickLocation} style={styles.locationPicker}>
          <View style={styles.locIcon}>
            <Ionicons name="location" size={20} color={COLORS.white} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.locPrimary}>
              {selectedLocationPath || 'Select a Storage Location'}
            </Text>
            <Text style={styles.locHint}>
              {selectedLocationId
                ? 'Tap to change cupboard, shelf, or drawer'
                : 'Required — choose from your hierarchical location tree'}
            </Text>
          </View>
          <Ionicons name="chevron-forward" size={20} color={COLORS.textSecondary} />
        </TouchableOpacity>

        {/* Object Cards */}
        <Text style={styles.sectionLabel}>Object Details</Text>
        {items.map((item, idx) => (
          <View key={item.tempId} style={styles.itemCard}>
            <AppInput
              label={items.length > 1 ? `Object #${idx + 1} Name *` : 'Object Name *'}
              placeholder="e.g., USB-C Laptop Charger"
              value={item.name}
              onChangeText={(val) => updateItem(idx, { name: val })}
            />

            <Text style={styles.catLabel}>Category</Text>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              style={{ marginBottom: SPACING.sm }}
            >
              <View style={styles.catRow}>
                {OBJECT_CATEGORIES.map((cat) => {
                  const active = item.category === cat;
                  return (
                    <TouchableOpacity
                      key={cat}
                      onPress={() => updateItem(idx, { category: cat })}
                      style={[styles.catPill, active && styles.catPillActive]}
                    >
                      <Text style={[styles.catPillText, active && styles.catPillTextActive]}>
                        {cat}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </ScrollView>
          </View>
        ))}

        {/* Extra Metadata */}
        <View style={styles.itemCard}>
          <View style={styles.twoCol}>
            <AppInput
              label="Color"
              placeholder="e.g., Black"
              value={color}
              onChangeText={setColor}
              containerStyle={{ flex: 1 }}
            />
            <AppInput
              label="Brand"
              placeholder="e.g., Sony"
              value={brand}
              onChangeText={setBrand}
              containerStyle={{ flex: 1 }}
            />
          </View>
          <AppInput
            label="Notes / Distinguishing Features"
            placeholder="e.g., Inside black zipper pouch on left side"
            multiline
            value={description}
            onChangeText={setDescription}
          />
          <AppInput
            label="Tags (comma-separated)"
            placeholder="charger, travel, work"
            value={tagsText}
            onChangeText={setTagsText}
          />
        </View>

        {/* Document & EasyOCR Privacy Controls (Module 8) */}
        <View style={styles.itemCard}>
          <View style={styles.switchRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.switchTitle}>Document / Warranty / Bill (OCR)</Text>
              <Text style={styles.switchSub}>
                Mark as searchable document with EasyOCR extracted text.
              </Text>
            </View>
            <Switch
              value={isDocument}
              onValueChange={setIsDocument}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.primarySoft }}
              thumbColor={isDocument ? COLORS.primary : COLORS.surface}
            />
          </View>

          {isDocument && (
            <View style={{ marginTop: SPACING.md }}>
              <View style={styles.switchRow}>
                <Text style={styles.switchSub}>
                  Store extracted text (sensitive fields auto-redacted)
                </Text>
                <Switch
                  value={storeOcrText}
                  onValueChange={setStoreOcrText}
                  trackColor={{ false: COLORS.borderStrong, true: COLORS.successBg }}
                  thumbColor={storeOcrText ? COLORS.success : COLORS.surface}
                />
              </View>
              {storeOcrText && (
                <AppInput
                  label="Extracted OCR Text (Editable before saving)"
                  placeholder="OCR text from warranty card, bill, or label..."
                  multiline
                  value={ocrText}
                  onChangeText={setOcrText}
                  containerStyle={{ marginTop: SPACING.sm }}
                />
              )}
            </View>
          )}
        </View>

        <AppButton
          title={`Save to Confirmed Location`}
          icon="checkmark-circle-outline"
          onPress={handleSave}
          loading={saving}
          fullWidth
          size="lg"
        />
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 48 },
  photoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.lg,
  },
  thumb: { width: 70, height: 70, borderRadius: RADIUS.md },
  thumbPlaceholder: {
    width: 70,
    height: 70,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  photoTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  sectionLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    color: COLORS.textSecondary,
    textTransform: 'uppercase',
    marginBottom: SPACING.sm,
  },
  locationPicker: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    borderWidth: 1.5,
    borderColor: COLORS.primary,
    marginBottom: SPACING.lg,
  },
  locIcon: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  locPrimary: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  locHint: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  itemCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
  },
  catLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    color: COLORS.textSecondary,
    marginBottom: 6,
  },
  catRow: { flexDirection: 'row', gap: 8 },
  catPill: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.surfaceSubtle,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  catPillActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  catPillText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  catPillTextActive: { color: COLORS.white },
  twoCol: { flexDirection: 'row', gap: SPACING.sm },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.md,
  },
  switchTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  switchSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, flex: 1 },
});
