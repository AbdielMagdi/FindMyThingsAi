/**
 * Reusable hooks for image selection (camera & gallery) and value debouncing.
 */
import * as ImagePicker from 'expo-image-picker';
import { useEffect, useState } from 'react';
import { Alert } from 'react-native';

export interface PickedImage {
  uri: string;
  width: number;
  height: number;
  source: 'camera' | 'gallery';
}

export function useImagePicker() {
  const [picking, setPicking] = useState(false);

  const pickFromGallery = async (): Promise<PickedImage | null> => {
    setPicking(true);
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) {
        Alert.alert(
          'Photo Library Permission Needed',
          'Please allow photo library access in device settings to pick images.'
        );
        return null;
      }

      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        allowsEditing: false,
        quality: 0.85,
      });

      if (result.canceled || !result.assets?.[0]) return null;
      const asset = result.assets[0];
      return {
        uri: asset.uri,
        width: asset.width || 1200,
        height: asset.height || 900,
        source: 'gallery',
      };
    } catch (err) {
      Alert.alert(
        'Gallery Error',
        err instanceof Error ? err.message : 'Unable to open photo gallery.'
      );
      return null;
    } finally {
      setPicking(false);
    }
  };

  const captureWithSystemCamera = async (): Promise<PickedImage | null> => {
    setPicking(true);
    try {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) {
        Alert.alert(
          'Camera Permission Needed',
          'Please allow camera access in device settings to photograph objects.'
        );
        return null;
      }

      const result = await ImagePicker.launchCameraAsync({
        mediaTypes: ['images'],
        allowsEditing: false,
        quality: 0.85,
      });

      if (result.canceled || !result.assets?.[0]) return null;
      const asset = result.assets[0];
      return {
        uri: asset.uri,
        width: asset.width || 1200,
        height: asset.height || 900,
        source: 'camera',
      };
    } catch (err) {
      Alert.alert(
        'Camera Error',
        err instanceof Error ? err.message : 'Unable to open device camera.'
      );
      return null;
    } finally {
      setPicking(false);
    }
  };

  return { picking, pickFromGallery, captureWithSystemCamera };
}

export function useDebounce<T>(value: T, delayMs = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}
