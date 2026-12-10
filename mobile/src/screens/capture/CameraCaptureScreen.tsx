import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { CameraType, CameraView, FlashMode, useCameraPermissions } from 'expo-camera';
import React, { useRef, useState } from 'react';
import {
  ActivityIndicator,
  Platform,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppButton } from '../../components';
import { useToast } from '../../context/ToastContext';
import { useImagePicker } from '../../hooks/useImagePicker';
import { AppStackParamList } from '../../navigation/types';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'CameraCapture'>;

export const CameraCaptureScreen: React.FC<Props> = ({ navigation, route }) => {
  const insets = useSafeAreaInsets();
  const { showToast } = useToast();
  const { pickFromGallery, captureWithSystemCamera, picking } = useImagePicker();

  const purpose = route.params?.purpose ?? 'register';
  const locationId = route.params?.locationId;
  const locationPath = route.params?.locationPath;

  const [permission, requestPermission] = useCameraPermissions();
  const [facing, setFacing] = useState<CameraType>('back');
  const [flash, setFlash] = useState<FlashMode>('off');
  const [capturing, setCapturing] = useState(false);
  const cameraRef = useRef<CameraView>(null);

  const proceedWithUri = (imageUri: string) => {
    navigation.navigate('ImagePreview', {
      imageUri,
      purpose,
      locationId,
      locationPath,
    });
  };

  const handleCapture = async () => {
    if (Platform.OS === 'web') {
      const picked = await pickFromGallery();
      if (picked) proceedWithUri(picked.uri);
      return;
    }

    if (!cameraRef.current) {
      const fallback = await captureWithSystemCamera();
      if (fallback) proceedWithUri(fallback.uri);
      return;
    }

    setCapturing(true);
    try {
      const photo = await cameraRef.current.takePictureAsync({ quality: 0.85 });
      if (photo?.uri) {
        proceedWithUri(photo.uri);
      } else {
        showToast('Could not capture photo. Please try again.', 'error');
      }
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Camera capture failed. Try gallery upload.',
        'error'
      );
    } finally {
      setCapturing(false);
    }
  };

  const handlePickGallery = async () => {
    const picked = await pickFromGallery();
    if (picked) proceedWithUri(picked.uri);
  };

  const handleManualEntry = () => {
    navigation.navigate('ObjectConfirmation', {
      isManual: true,
      draftItems: [
        {
          tempId: `manual-${Date.now()}`,
          name: '',
          category: 'Electronics',
        },
      ],
      selectedLocationId: locationId,
      selectedLocationPath: locationPath,
    });
  };

  const purposeTitle =
    purpose === 'image_search'
      ? 'Reference Photo Search'
      : purpose === 'compare'
        ? `Compare: ${locationPath?.split(' > ').pop() ?? 'Storage Area'}`
        : 'Scan Cupboard, Shelf or Item';

  // Permission / Web Fallback View
  if (Platform.OS === 'web' || (permission && !permission.granted)) {
    return (
      <View style={[styles.fallbackScreen, { paddingTop: Math.max(insets.top, 20) }]}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={styles.fallbackBack}
        >
          <Ionicons name="arrow-back" size={22} color={COLORS.textPrimary} />
        </TouchableOpacity>

        <View style={styles.fallbackBody}>
          <View style={styles.fallbackIcon}>
            <Ionicons name="camera-outline" size={44} color={COLORS.primary} />
          </View>
          <Text style={styles.fallbackTitle}>{purposeTitle}</Text>
          <Text style={styles.fallbackSub}>
            {Platform.OS === 'web'
              ? 'Choose a photograph of your shelf, drawer, or item to run object detection or visual search.'
              : 'Camera permission is needed to photograph shelves and belongings directly.'}
          </Text>

          {Platform.OS !== 'web' && (
            <AppButton
              title="Grant Camera Access"
              icon="camera"
              onPress={requestPermission}
              fullWidth
              style={{ marginBottom: SPACING.md }}
            />
          )}

          <AppButton
            title="Upload Photo from Gallery"
            icon="images-outline"
            variant={Platform.OS === 'web' ? 'primary' : 'outline'}
            loading={picking}
            onPress={handlePickGallery}
            fullWidth
            style={{ marginBottom: SPACING.md }}
          />

          {purpose === 'register' && (
            <AppButton
              title="Register Object Manually"
              icon="create-outline"
              variant="secondary"
              onPress={handleManualEntry}
              fullWidth
            />
          )}
        </View>
      </View>
    );
  }

  return (
    <View style={styles.cameraContainer}>
      <CameraView
        ref={cameraRef}
        style={StyleSheet.absoluteFill}
        facing={facing}
        flash={flash}
      />

      {/* Top Overlay Controls */}
      <View style={[styles.topOverlay, { paddingTop: Math.max(insets.top, 14) + 6 }]}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={styles.circleBtn}
        >
          <Ionicons name="close" size={24} color={COLORS.white} />
        </TouchableOpacity>

        <View style={styles.titlePill}>
          <Text style={styles.titlePillText} numberOfLines={1}>
            {purposeTitle}
          </Text>
        </View>

        <TouchableOpacity
          onPress={() => setFlash((f) => (f === 'off' ? 'on' : 'off'))}
          style={styles.circleBtn}
        >
          <Ionicons
            name={flash === 'on' ? 'flash' : 'flash-off'}
            size={20}
            color={flash === 'on' ? '#FDE047' : COLORS.white}
          />
        </TouchableOpacity>
      </View>

      {/* Framing Guide */}
      <View style={styles.guideWrap} pointerEvents="none">
        <View style={styles.guideFrame} />
        <Text style={styles.guideHint}>
          Keep cupboard, drawer, or item well-lit inside the frame
        </Text>
      </View>

      {/* Bottom Shutter & Actions */}
      <View style={[styles.bottomOverlay, { paddingBottom: Math.max(insets.bottom, 22) }]}>
        {purpose === 'register' && (
          <TouchableOpacity onPress={handleManualEntry} style={styles.manualLink}>
            <Ionicons name="create-outline" size={16} color={COLORS.white} />
            <Text style={styles.manualLinkText}>Manual Registration</Text>
          </TouchableOpacity>
        )}

        <View style={styles.shutterRow}>
          <TouchableOpacity
            onPress={handlePickGallery}
            disabled={picking}
            style={styles.sideAction}
          >
            <Ionicons name="images-outline" size={24} color={COLORS.white} />
            <Text style={styles.sideLabel}>Gallery</Text>
          </TouchableOpacity>

          <TouchableOpacity
            onPress={handleCapture}
            disabled={capturing}
            style={styles.shutterOuter}
            accessibilityLabel="Capture Photo"
          >
            <View style={styles.shutterInner}>
              {capturing && <ActivityIndicator color={COLORS.primary} />}
            </View>
          </TouchableOpacity>

          <TouchableOpacity
            onPress={() => setFacing((f) => (f === 'back' ? 'front' : 'back'))}
            style={styles.sideAction}
          >
            <Ionicons name="camera-reverse-outline" size={24} color={COLORS.white} />
            <Text style={styles.sideLabel}>Flip</Text>
          </TouchableOpacity>
        </View>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  cameraContainer: {
    flex: 1,
    backgroundColor: COLORS.black,
    justifyContent: 'space-between',
  },
  topOverlay: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: SPACING.lg,
    gap: SPACING.sm,
  },
  circleBtn: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: 'rgba(15, 23, 42, 0.58)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  titlePill: {
    flex: 1,
    backgroundColor: 'rgba(15, 23, 42, 0.62)',
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADIUS.full,
    alignItems: 'center',
  },
  titlePillText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.white,
    fontWeight: '700',
  },
  guideWrap: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: SPACING.xxl,
  },
  guideFrame: {
    width: '100%',
    aspectRatio: 4 / 3,
    borderRadius: RADIUS.xl,
    borderWidth: 2,
    borderColor: 'rgba(255,255,255,0.55)',
    borderStyle: 'dashed',
  },
  guideHint: {
    ...TYPOGRAPHY.caption,
    color: COLORS.white,
    marginTop: SPACING.md,
    backgroundColor: 'rgba(15,23,42,0.55)',
    paddingHorizontal: SPACING.md,
    paddingVertical: 5,
    borderRadius: RADIUS.full,
  },
  bottomOverlay: {
    backgroundColor: 'rgba(15, 23, 42, 0.72)',
    paddingTop: SPACING.md,
    paddingHorizontal: SPACING.xl,
    gap: SPACING.md,
  },
  manualLink: {
    flexDirection: 'row',
    alignSelf: 'center',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: RADIUS.full,
    backgroundColor: 'rgba(255,255,255,0.16)',
  },
  manualLinkText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.white,
    fontWeight: '600',
  },
  shutterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
  },
  sideAction: {
    alignItems: 'center',
    gap: 4,
    width: 68,
  },
  sideLabel: {
    color: COLORS.white,
    fontSize: 11,
    fontWeight: '600',
  },
  shutterOuter: {
    width: 74,
    height: 74,
    borderRadius: 37,
    borderWidth: 4,
    borderColor: COLORS.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  shutterInner: {
    width: 58,
    height: 58,
    borderRadius: 29,
    backgroundColor: COLORS.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  fallbackScreen: {
    flex: 1,
    backgroundColor: COLORS.background,
    paddingHorizontal: SPACING.xl,
  },
  fallbackBack: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  fallbackBody: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    maxWidth: 400,
    alignSelf: 'center',
    width: '100%',
  },
  fallbackIcon: {
    width: 88,
    height: 88,
    borderRadius: RADIUS.xl,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.xl,
  },
  fallbackTitle: {
    ...TYPOGRAPHY.h1,
    color: COLORS.textPrimary,
    textAlign: 'center',
    marginBottom: SPACING.sm,
  },
  fallbackSub: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
    textAlign: 'center',
    marginBottom: SPACING.xxl,
  },
});
