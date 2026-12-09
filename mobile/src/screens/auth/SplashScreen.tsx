import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

export const SplashScreen: React.FC = () => {
  return (
    <LinearGradient
      colors={['#0F172A', '#1E1B4B', '#312E81']}
      style={styles.container}
    >
      <View style={styles.logoCard}>
        <Ionicons name="scan-circle" size={58} color={COLORS.white} />
      </View>
      <Text style={styles.title}>FindMyThings AI</Text>
      <Text style={styles.subtitle}>
        Intelligent Visual Household Inventory
      </Text>
      <ActivityIndicator
        size="small"
        color={COLORS.primarySoft}
        style={styles.spinner}
      />
    </LinearGradient>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: SPACING.xxl,
  },
  logoCard: {
    width: 96,
    height: 96,
    borderRadius: RADIUS.xl,
    backgroundColor: 'rgba(255,255,255,0.12)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.xl,
  },
  title: {
    ...TYPOGRAPHY.hero,
    color: COLORS.white,
    letterSpacing: -0.5,
  },
  subtitle: {
    ...TYPOGRAPHY.body,
    color: COLORS.primarySoft,
    marginTop: SPACING.xs,
  },
  spinner: {
    marginTop: SPACING.xxxl,
  },
});
