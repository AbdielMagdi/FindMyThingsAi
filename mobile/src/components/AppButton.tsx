import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import {
  ActivityIndicator,
  StyleProp,
  StyleSheet,
  Text,
  TouchableOpacity,
  ViewStyle,
} from 'react-native';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../utils/theme';

type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger';
type ButtonSize = 'sm' | 'md' | 'lg';

interface AppButtonProps {
  title: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: keyof typeof Ionicons.glyphMap;
  loading?: boolean;
  disabled?: boolean;
  fullWidth?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}

export const AppButton: React.FC<AppButtonProps> = ({
  title,
  onPress,
  variant = 'primary',
  size = 'md',
  icon,
  loading = false,
  disabled = false,
  fullWidth = false,
  style,
  testID,
}) => {
  const isDisabled = disabled || loading;

  const bgColors: Record<ButtonVariant, string> = {
    primary: COLORS.primary,
    secondary: COLORS.primaryLight,
    outline: COLORS.surface,
    ghost: 'transparent',
    danger: COLORS.danger,
  };

  const textColors: Record<ButtonVariant, string> = {
    primary: COLORS.white,
    secondary: COLORS.primary,
    outline: COLORS.textPrimary,
    ghost: COLORS.primary,
    danger: COLORS.white,
  };

  const paddings: Record<ButtonSize, { v: number; h: number; font: number }> = {
    sm: { v: 8, h: 12, font: 13 },
    md: { v: 13, h: 18, font: 14 },
    lg: { v: 15, h: 22, font: 15 },
  };

  const p = paddings[size];

  return (
    <TouchableOpacity
      testID={testID}
      activeOpacity={0.78}
      disabled={isDisabled}
      onPress={onPress}
      style={[
        styles.base,
        {
          backgroundColor: bgColors[variant],
          paddingVertical: p.v,
          paddingHorizontal: p.h,
          borderWidth: variant === 'outline' ? 1 : 0,
          borderColor: variant === 'outline' ? COLORS.borderStrong : 'transparent',
          opacity: isDisabled ? 0.55 : 1,
        },
        variant === 'primary' && SHADOWS.sm,
        fullWidth && styles.fullWidth,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator size="small" color={textColors[variant]} />
      ) : (
        <>
          {icon && (
            <Ionicons name={icon} size={p.font + 3} color={textColors[variant]} />
          )}
          <Text
            style={[
              styles.label,
              { color: textColors[variant], fontSize: p.font },
            ]}
          >
            {title}
          </Text>
        </>
      )}
    </TouchableOpacity>
  );
};

const styles = StyleSheet.create({
  base: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: RADIUS.md,
    gap: SPACING.sm,
  },
  fullWidth: {
    width: '100%',
  },
  label: {
    ...TYPOGRAPHY.bodySemibold,
  },
});
