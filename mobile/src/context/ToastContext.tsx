/**
 * Non-blocking Toast notification context for crisp user feedback.
 */
import { Ionicons } from '@expo/vector-icons';
import React, { createContext, useCallback, useContext, useRef, useState } from 'react';
import { Animated, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../utils/theme';

type ToastVariant = 'success' | 'error' | 'info' | 'warning';

interface ToastState {
  message: string;
  variant: ToastVariant;
  visible: boolean;
}

interface ToastContextValue {
  showToast: (message: string, variant?: ToastVariant) => void;
}

const ToastContext = createContext<ToastContextValue | undefined>(undefined);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toast, setToast] = useState<ToastState>({
    message: '',
    variant: 'info',
    visible: false,
  });
  const opacity = useRef(new Animated.Value(0)).current;
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const hide = useCallback(() => {
    Animated.timing(opacity, {
      toValue: 0,
      duration: 180,
      useNativeDriver: true,
    }).start(() => {
      setToast((prev) => ({ ...prev, visible: false }));
    });
  }, [opacity]);

  const showToast = useCallback(
    (message: string, variant: ToastVariant = 'info') => {
      if (timerRef.current) clearTimeout(timerRef.current);
      setToast({ message, variant, visible: true });
      Animated.timing(opacity, {
        toValue: 1,
        duration: 200,
        useNativeDriver: true,
      }).start();
      timerRef.current = setTimeout(hide, 3200);
    },
    [hide, opacity]
  );

  const palette: Record<ToastVariant, { bg: string; icon: keyof typeof Ionicons.glyphMap }> = {
    success: { bg: COLORS.success, icon: 'checkmark-circle' },
    error: { bg: COLORS.danger, icon: 'alert-circle' },
    warning: { bg: COLORS.warning, icon: 'warning' },
    info: { bg: COLORS.navy, icon: 'information-circle' },
  };

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      {toast.visible && (
        <Animated.View
          pointerEvents="box-none"
          style={[styles.container, { opacity }]}
        >
          <TouchableOpacity
            activeOpacity={0.9}
            onPress={hide}
            style={[styles.pill, { backgroundColor: palette[toast.variant].bg }]}
          >
            <Ionicons name={palette[toast.variant].icon} size={18} color={COLORS.white} />
            <Text style={styles.text} numberOfLines={3}>
              {toast.message}
            </Text>
          </TouchableOpacity>
        </Animated.View>
      )}
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside ToastProvider');
  return ctx;
}

const styles = StyleSheet.create({
  container: {
    position: 'absolute',
    bottom: 92,
    left: SPACING.lg,
    right: SPACING.lg,
    alignItems: 'center',
    zIndex: 9999,
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderRadius: RADIUS.md,
    maxWidth: 460,
    width: '100%',
    ...SHADOWS.md,
  },
  text: {
    ...TYPOGRAPHY.bodyMedium,
    color: COLORS.white,
    flex: 1,
  },
});
