import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import { Image, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AppButton, ScreenHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { useImagePicker } from '../../hooks/useImagePicker';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'ImageSearch'>;

export const ImageSearchScreen: React.FC<Props> = ({ navigation, route }) => {
  const { activeHousehold } = useHousehold();
  const { showToast } = useToast();
  const { pickFromGallery, picking } = useImagePicker();

  const [imageUri, setImageUri] = useState<string | null>(
    route.params?.initialImageUri ?? null
  );
  const [searching, setSearching] = useState(false);

  const handlePick = async () => {
    const picked = await pickFromGallery();
    if (picked) setImageUri(picked.uri);
  };

  const handleSearch = async () => {
    if (!imageUri) {
      showToast('Select or capture a reference image first.', 'warning');
      return;
    }
    if (!activeHousehold) {
      showToast('No active household selected.', 'error');
      return;
    }

    setSearching(true);
    try {
      const searchResponse = await getApiService().searchByImage(
        activeHousehold.id,
        imageUri
      );
      navigation.navigate('SearchResults', {
        searchResponse,
        referenceImageUri: imageUri,
      });
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Image search failed.', 'error');
    } finally {
      setSearching(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Visual Image Search"
        subtitle="CLIP embeddings & FAISS similarity retrieval"
        onBack={() => navigation.goBack()}
        showModeIndicator
      />

      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.previewBox}>
          {imageUri ? (
            <Image source={{ uri: imageUri }} style={styles.img} resizeMode="cover" />
          ) : (
            <View style={styles.emptyPreview}>
              <Ionicons name="image-outline" size={50} color={COLORS.primary} />
              <Text style={styles.emptyTitle}>Upload a Reference Photo</Text>
              <Text style={styles.emptySub}>
                Snap a similar item, product box, or photo from your gallery to find
                matching belongings in your household.
              </Text>
            </View>
          )}
        </View>

        <View style={styles.pickRow}>
          <AppButton
            title="Use Camera"
            icon="camera-outline"
            variant="outline"
            onPress={() =>
              navigation.navigate('CameraCapture', { purpose: 'image_search' })
            }
            style={{ flex: 1 }}
          />
          <AppButton
            title="Pick from Gallery"
            icon="images-outline"
            variant="secondary"
            loading={picking}
            onPress={handlePick}
            style={{ flex: 1 }}
          />
        </View>

        <AppButton
          title="Find Visually Similar Items"
          icon="search-outline"
          onPress={handleSearch}
          loading={searching}
          disabled={!imageUri}
          fullWidth
          size="lg"
        />
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, gap: SPACING.lg },
  previewBox: {
    height: 300,
    borderRadius: RADIUS.xl,
    overflow: 'hidden',
    backgroundColor: COLORS.surface,
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: COLORS.borderStrong,
    ...SHADOWS.sm,
  },
  img: { width: '100%', height: '100%' },
  emptyPreview: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: SPACING.xxl,
    gap: SPACING.sm,
  },
  emptyTitle: { ...TYPOGRAPHY.h3, color: COLORS.textPrimary },
  emptySub: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
    textAlign: 'center',
  },
  pickRow: { flexDirection: 'row', gap: SPACING.sm },
});
