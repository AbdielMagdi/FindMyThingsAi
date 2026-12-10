import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Audio } from 'expo-av';
import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, AppInput, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'VoiceSearch'>;

const SAMPLE_VOICE_PROMPTS = [
  'Where is my charger?',
  'Where did I keep my headphones?',
  'Find my black calculator',
  'Find the small screwdriver',
];

export const VoiceSearchScreen: React.FC<Props> = ({ navigation }) => {
  const { activeHousehold } = useHousehold();
  const { useMockApi } = useAppConfig();
  const { showToast } = useToast();

  const [isRecording, setIsRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [audioUri, setAudioUri] = useState<string | null>(null);
  const [transcript, setTranscript] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const recordingRef = useRef<Audio.Recording | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pulseAnim = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    if (isRecording) {
      Animated.loop(
        Animated.sequence([
          Animated.timing(pulseAnim, {
            toValue: 1.18,
            duration: 600,
            useNativeDriver: true,
          }),
          Animated.timing(pulseAnim, {
            toValue: 1,
            duration: 600,
            useNativeDriver: true,
          }),
        ])
      ).start();
    } else {
      pulseAnim.stopAnimation();
      pulseAnim.setValue(1);
    }
  }, [isRecording, pulseAnim]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (recordingRef.current) {
        recordingRef.current.stopAndUnloadAsync().catch(() => {});
      }
    };
  }, []);

  const startRecording = async () => {
    try {
      const perm = await Audio.requestPermissionsAsync();
      if (!perm.granted) {
        showToast(
          'Microphone permission denied. You can still type or choose a spoken query below.',
          'warning'
        );
        return;
      }

      await Audio.setAudioModeAsync({
        allowsRecordingIOS: true,
        playsInSilentModeIOS: true,
      });

      const { recording } = await Audio.Recording.createAsync(
        Audio.RecordingOptionsPresets.HIGH_QUALITY
      );
      recordingRef.current = recording;
      setAudioUri(null);
      setElapsedSec(0);
      setIsRecording(true);

      timerRef.current = setInterval(() => {
        setElapsedSec((s) => s + 1);
      }, 1000);
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : 'Microphone unavailable on this device. Use the transcript box below.',
        'warning'
      );
    }
  };

  const stopRecording = async () => {
    if (timerRef.current) clearInterval(timerRef.current);
    setIsRecording(false);
    try {
      if (recordingRef.current) {
        await recordingRef.current.stopAndUnloadAsync();
        const uri = recordingRef.current.getURI();
        recordingRef.current = null;
        if (uri) {
          setAudioUri(uri);
          if (useMockApi && !transcript) {
            setTranscript('Where is my charger?');
          }
          showToast('Voice clip recorded! Ready to transcribe & search.', 'success');
        }
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Stop recording error', 'error');
    }
  };

  const handleSubmitVoiceSearch = async () => {
    if (!activeHousehold) {
      showToast('No active household selected.', 'error');
      return;
    }
    if (!audioUri && !transcript.trim()) {
      showToast('Record a voice clip or enter a spoken query first.', 'warning');
      return;
    }

    setSubmitting(true);
    try {
      const searchResponse = await getApiService().searchByVoice(
        activeHousehold.id,
        {
          audioUri: audioUri ?? undefined,
          fallbackTranscript: transcript.trim() || undefined,
        }
      );
      navigation.navigate('SearchResults', { searchResponse });
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Voice search failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Voice Search"
        subtitle="Speak naturally to find your items"
        onBack={() => navigation.goBack()}
        showModeIndicator
      />

      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <View style={styles.micStage}>
          <Animated.View
            style={[
              styles.pulseRing,
              {
                transform: [{ scale: pulseAnim }],
                backgroundColor: isRecording
                  ? 'rgba(239, 68, 68, 0.16)'
                  : COLORS.primaryLight,
              },
            ]}
          >
            <TouchableOpacity
              onPress={isRecording ? stopRecording : startRecording}
              style={[
                styles.micBtn,
                { backgroundColor: isRecording ? COLORS.danger : COLORS.primary },
              ]}
              accessibilityLabel={isRecording ? 'Stop recording' : 'Start voice recording'}
            >
              <Ionicons
                name={isRecording ? 'stop' : 'mic'}
                size={40}
                color={COLORS.white}
              />
            </TouchableOpacity>
          </Animated.View>

          <Text style={styles.micStatus}>
            {isRecording
              ? `Listening... 00:${String(elapsedSec).padStart(2, '0')}`
              : audioUri
                ? 'Voice query recorded'
                : 'Tap microphone and ask a question'}
          </Text>
          <Text style={styles.micHint}>
            Audio is converted via Speech-to-Text and matched against semantic embeddings.
          </Text>
        </View>

        <View style={styles.card}>
          <AppInput
            label="Transcript Preview / Manual Voice Override"
            placeholder="e.g., Where did I keep my headphones?"
            leftIcon="chatbox-ellipses-outline"
            value={transcript}
            onChangeText={setTranscript}
            helperText="In Live FastAPI mode, uploaded audio is transcribed by the backend STT engine."
          />

          <Text style={styles.sampleLabel}>Quick Spoken Examples</Text>
          <View style={styles.sampleWrap}>
            {SAMPLE_VOICE_PROMPTS.map((sample) => (
              <TouchableOpacity
                key={sample}
                onPress={() => setTranscript(sample)}
                style={styles.sampleChip}
              >
                <Text style={styles.sampleText}>{sample}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>

        <AppButton
          title="Transcribe & Search"
          icon="search-outline"
          onPress={handleSubmitVoiceSearch}
          loading={submitting}
          disabled={!audioUri && !transcript.trim()}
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
  micStage: {
    alignItems: 'center',
    paddingVertical: SPACING.xxl,
  },
  pulseRing: {
    width: 132,
    height: 132,
    borderRadius: 66,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.lg,
  },
  micBtn: {
    width: 92,
    height: 92,
    borderRadius: 46,
    alignItems: 'center',
    justifyContent: 'center',
    ...SHADOWS.lg,
  },
  micStatus: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary },
  micHint: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    textAlign: 'center',
    marginTop: 4,
    maxWidth: 290,
  },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.lg,
  },
  sampleLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    color: COLORS.textSecondary,
    marginBottom: SPACING.sm,
  },
  sampleWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  sampleChip: {
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.full,
  },
  sampleText: { ...TYPOGRAPHY.caption, color: COLORS.primary },
});
