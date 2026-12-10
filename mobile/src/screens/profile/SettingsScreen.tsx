import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import {
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, AppInput, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { realApiService } from '../../services';
import { HealthCheckResponse } from '../../types/api';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';
import { isValidUrl } from '../../utils/validation';

type Props = NativeStackScreenProps<AppStackParamList, 'Settings'>;

const FRESHNESS_DAY_OPTIONS = [7, 14, 30];

export const SettingsScreen: React.FC<Props> = ({ navigation }) => {
  const {
    apiBaseUrl,
    useMockApi,
    ocrRedactSensitive,
    freshnessAlertDays,
    updateApiBaseUrl,
    toggleMockApi,
    setOcrRedactSensitive,
    setFreshnessAlertDays,
    resetOnboarding,
  } = useAppConfig();
  const { logout } = useAuth();
  const { showToast } = useToast();

  const [urlDraft, setUrlDraft] = useState(apiBaseUrl);
  const [testing, setTesting] = useState(false);
  const [healthResult, setHealthResult] = useState<HealthCheckResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const handleSaveUrl = async () => {
    if (!isValidUrl(urlDraft)) {
      showToast('Enter a valid http:// or https:// FastAPI URL.', 'warning');
      return;
    }
    await updateApiBaseUrl(urlDraft);
    showToast('FastAPI backend URL saved', 'success');
  };

  const handleTestBackend = async () => {
    if (!isValidUrl(urlDraft)) {
      showToast('Enter a valid URL before testing.', 'warning');
      return;
    }
    await updateApiBaseUrl(urlDraft);
    setTesting(true);
    setHealthError(null);
    setHealthResult(null);
    try {
      const res = await realApiService.checkHealth();
      setHealthResult(res);
      showToast('FastAPI backend reachable!', 'success');
    } catch (err) {
      setHealthError(
        err instanceof Error ? err.message : 'Unable to reach FastAPI backend.'
      );
      showToast('Backend unreachable — check server or URL', 'error');
    } finally {
      setTesting(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Settings"
        subtitle="API backend, OCR privacy & temporal alerts"
        onBack={() => navigation.goBack()}
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* API Mode & FastAPI Integration */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Backend Integration</Text>

          <View style={styles.rowBetween}>
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>UI Mock Data Mode</Text>
              <Text style={styles.rowSub}>
                Turn OFF to connect directly to your running FastAPI + ML backend.
              </Text>
            </View>
            <Switch
              value={useMockApi}
              onValueChange={async (val) => {
                // Sign out first so tokens from Mock/Live modes never mix
                await logout();
                await toggleMockApi(val);
                showToast(
                  val
                    ? 'Switched to UI Mock Mode — please sign in.'
                    : 'Switched to Live FastAPI Backend — please sign in.',
                  'info'
                );
              }}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.primarySoft }}
              thumbColor={useMockApi ? COLORS.primary : COLORS.surface}
            />
          </View>

          <View style={styles.divider} />

          <AppInput
            label="FastAPI Base URL"
            leftIcon="server-outline"
            placeholder="http://localhost:8000/api/v1"
            autoCapitalize="none"
            value={urlDraft}
            onChangeText={setUrlDraft}
            helperText="Use http://10.0.2.2:8000/api/v1 on Android Emulator, or your PC LAN IP on a physical phone."
          />

          <View style={styles.btnRow}>
            <AppButton
              title="Save URL"
              variant="outline"
              size="sm"
              onPress={handleSaveUrl}
              style={{ flex: 1 }}
            />
            <AppButton
              title="Test /health"
              icon="pulse-outline"
              size="sm"
              loading={testing}
              onPress={handleTestBackend}
              style={{ flex: 1 }}
            />
          </View>

          {healthResult && (
            <View style={styles.healthOk}>
              <Text style={styles.healthOkTitle}>
                Backend Status: {healthResult.status.toUpperCase()}
              </Text>
              {healthResult.models_loaded && (
                <Text style={styles.healthOkBody}>
                  YOLO: {healthResult.models_loaded.yolo ? 'Ready' : 'Offline'} · CLIP:{' '}
                  {healthResult.models_loaded.clip ? 'Ready' : 'Offline'} · FAISS:{' '}
                  {healthResult.models_loaded.faiss ? 'Ready' : 'Offline'} · EasyOCR:{' '}
                  {healthResult.models_loaded.easyocr ? 'Ready' : 'Offline'}
                </Text>
              )}
            </View>
          )}

          {healthError && (
            <View style={styles.healthErr}>
              <Ionicons name="alert-circle-outline" size={16} color={COLORS.danger} />
              <Text style={styles.healthErrText}>{healthError}</Text>
            </View>
          )}
        </View>

        {/* OCR Privacy (Module 8) */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Document OCR Privacy</Text>
          <View style={styles.rowBetween}>
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>Auto-Redact Sensitive Text</Text>
              <Text style={styles.rowSub}>
                Automatically mask card numbers, IDs, and PIN codes before storing EasyOCR
                extracted text.
              </Text>
            </View>
            <Switch
              value={ocrRedactSensitive}
              onValueChange={setOcrRedactSensitive}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.successBg }}
              thumbColor={ocrRedactSensitive ? COLORS.success : COLORS.surface}
            />
          </View>
        </View>

        {/* Temporal Freshness Threshold */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Temporal Location Intelligence</Text>
          <Text style={styles.rowSub}>
            Remind to re-verify item locations after:
          </Text>
          <View style={styles.dayRow}>
            {FRESHNESS_DAY_OPTIONS.map((days) => {
              const active = freshnessAlertDays === days;
              return (
                <TouchableOpacity
                  key={days}
                  onPress={() => setFreshnessAlertDays(days)}
                  style={[styles.dayChip, active && styles.dayChipActive]}
                >
                  <Text style={[styles.dayText, active && styles.dayTextActive]}>
                    {days} days
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </View>

        {/* App Info */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>About FindMyThings AI</Text>
          <Text style={styles.aboutText}>
            Version 1.0.0 · Mobile Frontend (Member 1){'\n'}
            Built with React Native, Expo, TypeScript & FastAPI Shared Contracts.
          </Text>
          <AppButton
            title="Reset Onboarding Intro"
            variant="ghost"
            size="sm"
            onPress={async () => {
              await resetOnboarding();
              showToast('Onboarding will appear on next sign-out.', 'info');
            }}
            style={{ alignSelf: 'flex-start', marginTop: SPACING.sm }}
          />
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 44, gap: SPACING.md },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  sectionTitle: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    color: COLORS.primary,
    textTransform: 'uppercase',
    marginBottom: SPACING.md,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.md,
  },
  rowTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  rowSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 2 },
  divider: { height: 1, backgroundColor: COLORS.border, marginVertical: SPACING.md },
  btnRow: { flexDirection: 'row', gap: SPACING.sm },
  healthOk: {
    marginTop: SPACING.md,
    backgroundColor: COLORS.successBg,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
  },
  healthOkTitle: { ...TYPOGRAPHY.caption, fontWeight: '700', color: COLORS.successText },
  healthOkBody: { fontSize: 12, color: COLORS.successText, marginTop: 3 },
  healthErr: {
    marginTop: SPACING.md,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.dangerBg,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
  },
  healthErrText: { ...TYPOGRAPHY.caption, color: COLORS.dangerText, flex: 1 },
  dayRow: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.md },
  dayChip: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
  },
  dayChipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  dayText: { ...TYPOGRAPHY.caption, fontWeight: '700', color: COLORS.textSecondary },
  dayTextActive: { color: COLORS.white },
  aboutText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, lineHeight: 19 },
});
