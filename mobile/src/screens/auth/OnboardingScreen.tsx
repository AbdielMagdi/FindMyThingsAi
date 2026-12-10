import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useRef, useState } from 'react';
import {
  Dimensions,
  FlatList,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
  ViewToken,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppButton } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { AuthStackParamList } from '../../navigation/types';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AuthStackParamList, 'Onboarding'>;

interface Slide {
  id: string;
  icon: keyof typeof Ionicons.glyphMap;
  tint: string;
  tintBg: string;
  title: string;
  description: string;
}

const SLIDES: Slide[] = [
  {
    id: 'vision',
    icon: 'camera-outline',
    tint: COLORS.primary,
    tintBg: COLORS.primaryLight,
    title: 'Snap Shelves, Detect Everything',
    description:
      'Photograph cupboards, drawers, or individual belongings. YOLO detects multiple objects automatically so you confirm names and storage spots in seconds.',
  },
  {
    id: 'search',
    icon: 'search-outline',
    tint: COLORS.accent,
    tintBg: COLORS.accentLight,
    title: 'Search by Text, Photo, or Voice',
    description:
      'Ask naturally — "Where is my charger?" — speak aloud, or upload a reference photo. Semantic embeddings and CLIP similarity find the exact item and shelf.',
  },
  {
    id: 'freshness',
    icon: 'time-outline',
    tint: COLORS.success,
    tintBg: COLORS.successBg,
    title: 'Honest Location Freshness & Diff',
    description:
      'Track full location history, detect added or missing items when re-scanning a cupboard, and see clear freshness scores instead of stale guesses.',
  },
];

const { width: SCREEN_WIDTH } = Dimensions.get('window');

export const OnboardingScreen: React.FC<Props> = ({ navigation }) => {
  const insets = useSafeAreaInsets();
  const { completeOnboarding } = useAppConfig();
  const [activeIdx, setActiveIdx] = useState(0);
  const flatListRef = useRef<FlatList<Slide>>(null);

  const onViewableItemsChanged = useRef(
    ({ viewableItems }: { viewableItems: ViewToken[] }) => {
      if (viewableItems[0]?.index != null) {
        setActiveIdx(viewableItems[0].index);
      }
    }
  ).current;

  const finish = async () => {
    await completeOnboarding();
    navigation.replace('Login');
  };

  const handleNext = () => {
    if (activeIdx < SLIDES.length - 1) {
      flatListRef.current?.scrollToIndex({ index: activeIdx + 1, animated: true });
    } else {
      finish();
    }
  };

  return (
    <View style={[styles.container, { paddingTop: Math.max(insets.top, 16) }]}>
      <View style={styles.topRow}>
        <Text style={styles.brand}>FindMyThings AI</Text>
        <TouchableOpacity onPress={finish}>
          <Text style={styles.skip}>Skip</Text>
        </TouchableOpacity>
      </View>

      <FlatList
        ref={flatListRef}
        data={SLIDES}
        keyExtractor={(item) => item.id}
        horizontal
        pagingEnabled
        showsHorizontalScrollIndicator={false}
        onViewableItemsChanged={onViewableItemsChanged}
        viewabilityConfig={{ viewAreaCoveragePercentThreshold: 50 }}
        renderItem={({ item }) => (
          <View style={[styles.slide, { width: SCREEN_WIDTH }]}>
            <View style={[styles.iconBox, { backgroundColor: item.tintBg }]}>
              <Ionicons name={item.icon} size={58} color={item.tint} />
            </View>
            <Text style={styles.title}>{item.title}</Text>
            <Text style={styles.desc}>{item.description}</Text>
          </View>
        )}
      />

      <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, 24) }]}>
        <View style={styles.dots}>
          {SLIDES.map((s, idx) => (
            <View
              key={s.id}
              style={[
                styles.dot,
                idx === activeIdx && styles.activeDot,
              ]}
            />
          ))}
        </View>

        <AppButton
          title={activeIdx === SLIDES.length - 1 ? 'Get Started' : 'Continue'}
          onPress={handleNext}
          fullWidth
          size="lg"
          icon={activeIdx === SLIDES.length - 1 ? 'arrow-forward' : undefined}
        />
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  topRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: SPACING.xl,
    paddingVertical: SPACING.md,
  },
  brand: {
    ...TYPOGRAPHY.h3,
    color: COLORS.primary,
  },
  skip: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textSecondary,
  },
  slide: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: SPACING.xxxl,
  },
  iconBox: {
    width: 124,
    height: 124,
    borderRadius: RADIUS.xl,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.xxl,
  },
  title: {
    ...TYPOGRAPHY.h1,
    color: COLORS.textPrimary,
    textAlign: 'center',
    marginBottom: SPACING.md,
  },
  desc: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
  },
  footer: {
    paddingHorizontal: SPACING.xl,
    gap: SPACING.xl,
  },
  dots: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: SPACING.sm,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: COLORS.borderStrong,
  },
  activeDot: {
    width: 26,
    backgroundColor: COLORS.primary,
  },
});
