import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useEffect, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppButton, AppInput } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { AuthStackParamList } from '../../navigation/types';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';
import { isValidEmail } from '../../utils/validation';

type Props = NativeStackScreenProps<AuthStackParamList, 'Login'>;

export const LoginScreen: React.FC<Props> = ({ navigation }) => {
  const insets = useSafeAreaInsets();
  const { login } = useAuth();
  const { useMockApi, toggleMockApi, apiBaseUrl } = useAppConfig();
  const { showToast } = useToast();

  const [email, setEmail] = useState(useMockApi ? 'abinaya@findmythings.ai' : '');
  const [password, setPassword] = useState(useMockApi ? 'password123' : '');
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setAuthError(null);
    if (useMockApi) {
      setEmail('abinaya@findmythings.ai');
      setPassword('password123');
    } else {
      setEmail('');
      setPassword('');
    }
  }, [useMockApi]);

  const handleLogin = async () => {
    const eErr = isValidEmail(email) ? null : 'Please enter a valid email address.';
    const pErr = password.trim().length > 0 ? null : 'Password is required.';
    setEmailError(eErr);
    setPasswordError(pErr);
    setAuthError(null);
    if (eErr || pErr) return;

    setSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      showToast('Welcome back to FindMyThings AI', 'success');
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : 'Unable to sign in. Please try again.';
      setAuthError(msg);
      showToast(msg, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView
        contentContainerStyle={[
          styles.scroll,
          { paddingTop: Math.max(insets.top, 20) + 16 },
        ]}
        keyboardShouldPersistTaps="handled"
      >
        <View style={styles.header}>
          <View style={styles.logoBadge}>
            <Ionicons name="scan-outline" size={30} color={COLORS.white} />
          </View>
          <Text style={styles.title}>Welcome back</Text>
          <Text style={styles.subtitle}>
            Sign in to access your shared household visual inventory.
          </Text>
        </View>

        <View style={styles.card}>
          <AppInput
            label="Email Address"
            leftIcon="mail-outline"
            placeholder="you@example.com"
            autoCapitalize="none"
            keyboardType="email-address"
            value={email}
            onChangeText={(t) => {
              setEmail(t);
              if (emailError) setEmailError(null);
            }}
            error={emailError}
          />

          <AppInput
            label="Password"
            leftIcon="lock-closed-outline"
            placeholder="Enter your password"
            isPassword
            value={password}
            onChangeText={(t) => {
              setPassword(t);
              if (passwordError) setPasswordError(null);
            }}
            error={passwordError}
          />

          {authError && (
            <View style={styles.authErrorBox}>
              <Ionicons name="alert-circle-outline" size={16} color={COLORS.danger} />
              <Text style={styles.authErrorText}>{authError}</Text>
            </View>
          )}

          <AppButton
            title="Sign In"
            onPress={handleLogin}
            loading={submitting}
            fullWidth
            size="lg"
            style={styles.submitBtn}
          />

          <View style={styles.modeCard}>
            <View style={styles.modeHeader}>
              <Ionicons
                name={useMockApi ? 'flask-outline' : 'server-outline'}
                size={16}
                color={useMockApi ? COLORS.warningText : COLORS.successText}
              />
              <Text style={styles.modeTitle}>
                {useMockApi ? 'UI Mock API Mode Active' : 'Live FastAPI Backend Mode'}
              </Text>
            </View>
            <Text style={styles.modeSub}>
              {useMockApi
                ? 'Uses local in-memory mock data for standalone frontend testing.'
                : `Connecting to: ${apiBaseUrl}`}
            </Text>
            <TouchableOpacity
              onPress={() => toggleMockApi(!useMockApi)}
              style={styles.modeToggleBtn}
            >
              <Text style={styles.modeToggleText}>
                {useMockApi ? 'Switch to Live FastAPI Backend' : 'Switch to UI Mock Mode'}
              </Text>
            </TouchableOpacity>
          </View>
        </View>

        <View style={styles.footerRow}>
          <Text style={styles.footerText}>New to FindMyThings AI?</Text>
          <TouchableOpacity onPress={() => navigation.navigate('Register')}>
            <Text style={styles.footerLink}>Create an account</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
};

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: COLORS.background },
  scroll: {
    flexGrow: 1,
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl,
    justifyContent: 'center',
  },
  header: {
    marginBottom: SPACING.xxl,
  },
  logoBadge: {
    width: 56,
    height: 56,
    borderRadius: RADIUS.lg,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.lg,
    ...SHADOWS.md,
  },
  title: {
    ...TYPOGRAPHY.hero,
    color: COLORS.textPrimary,
  },
  subtitle: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
    marginTop: SPACING.xs,
  },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.xl,
    borderWidth: 1,
    borderColor: COLORS.border,
    ...SHADOWS.sm,
  },
  submitBtn: {
    marginTop: SPACING.sm,
  },
  authErrorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.xs,
    backgroundColor: COLORS.dangerBg,
    padding: SPACING.sm,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.sm,
  },
  authErrorText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.dangerText,
    flex: 1,
  },
  modeCard: {
    marginTop: SPACING.xl,
    padding: SPACING.md,
    backgroundColor: COLORS.surfaceSubtle,
    borderRadius: RADIUS.md,
  },
  modeHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  modeTitle: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    color: COLORS.textPrimary,
  },
  modeSub: {
    fontSize: 12,
    color: COLORS.textSecondary,
    marginTop: 3,
  },
  modeToggleBtn: {
    marginTop: SPACING.sm,
  },
  modeToggleText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.primary,
    fontWeight: '700',
  },
  footerRow: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 6,
    marginTop: SPACING.xxl,
  },
  footerText: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
  },
  footerLink: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.primary,
  },
});
