import { Ionicons } from '@expo/vector-icons';
import { BottomTabNavigationProp } from '@react-navigation/bottom-tabs';
import {
  CompositeNavigationProp,
  RouteProp,
  useNavigation,
  useRoute,
} from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import React, { useEffect, useState } from 'react';
import {
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, ScreenHeader, SectionHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList, MainTabParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type SearchNav = CompositeNavigationProp<
  BottomTabNavigationProp<MainTabParamList, 'SearchTab'>,
  NativeStackNavigationProp<AppStackParamList>
>;

const EXAMPLE_QUERIES = [
  'Where is my charger?',
  'Find my black calculator',
  'Where did I keep my headphones?',
  'Find the small screwdriver',
  'Sony warranty card',
];

export const SearchScreen: React.FC = () => {
  const navigation = useNavigation<SearchNav>();
  const route = useRoute<RouteProp<MainTabParamList, 'SearchTab'>>();
  const { activeHousehold } = useHousehold();
  const { showToast } = useToast();

  const [query, setQuery] = useState(route.params?.initialQuery ?? '');
  const [docsOnly, setDocsOnly] = useState(false);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    if (route.params?.initialQuery) {
      setQuery(route.params.initialQuery);
    }
  }, [route.params?.initialQuery]);

  const runTextSearch = async (textOverride?: string) => {
    const q = (textOverride ?? query).trim();
    if (!q) {
      showToast('Enter a search query first.', 'warning');
      return;
    }
    if (!activeHousehold) {
      showToast('No active household selected.', 'error');
      return;
    }

    setSearching(true);
    try {
      const searchResponse = await getApiService().searchByText(
        activeHousehold.id,
        q,
        { documents_only: docsOnly }
      );
      navigation.navigate('SearchResults', { searchResponse });
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Search failed.', 'error');
    } finally {
      setSearching(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Intelligent Search"
        subtitle="Semantic text, CLIP image & voice retrieval"
        showModeIndicator
      />

      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        {/* Semantic Text Search Card */}
        <View style={styles.searchCard}>
          <Text style={styles.cardTitle}>Ask Naturally</Text>
          <Text style={styles.cardSub}>
            Uses keyword matching + Sentence Transformers semantic embeddings.
          </Text>

          <View style={styles.inputRow}>
            <Ionicons name="search" size={20} color={COLORS.primary} />
            <TextInput
              value={query}
              onChangeText={setQuery}
              placeholder="Where did I keep my headphones?"
              placeholderTextColor={COLORS.textMuted}
              returnKeyType="search"
              onSubmitEditing={() => runTextSearch()}
              style={styles.input}
            />
            {query.length > 0 && (
              <TouchableOpacity onPress={() => setQuery('')}>
                <Ionicons name="close-circle" size={19} color={COLORS.textMuted} />
              </TouchableOpacity>
            )}
          </View>

          <View style={styles.docToggleRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.docToggleLabel}>Search OCR Documents Only</Text>
              <Text style={styles.docToggleSub}>
                Restrict results to warranty cards, bills & labels
              </Text>
            </View>
            <Switch
              value={docsOnly}
              onValueChange={setDocsOnly}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.primarySoft }}
              thumbColor={docsOnly ? COLORS.primary : COLORS.surface}
            />
          </View>

          <AppButton
            title="Search Inventory"
            icon="sparkles-outline"
            onPress={() => runTextSearch()}
            loading={searching}
            fullWidth
            size="lg"
          />
        </View>

        {/* Multimodal Search Cards: Image + Voice */}
        <SectionHeader title="Other Search Modes" />
        <View style={styles.modesRow}>
          <TouchableOpacity
            style={styles.modeCard}
            onPress={() => navigation.navigate('ImageSearch', {})}
          >
            <View style={[styles.modeIcon, { backgroundColor: COLORS.accentLight }]}>
              <Ionicons name="image-outline" size={26} color={COLORS.accent} />
            </View>
            <Text style={styles.modeTitle}>Image Search</Text>
            <Text style={styles.modeSub}>
              Upload a reference photo (CLIP + FAISS visual match)
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.modeCard}
            onPress={() => navigation.navigate('VoiceSearch')}
          >
            <View style={[styles.modeIcon, { backgroundColor: COLORS.primaryLight }]}>
              <Ionicons name="mic-outline" size={26} color={COLORS.primary} />
            </View>
            <Text style={styles.modeTitle}>Voice Search</Text>
            <Text style={styles.modeSub}>
              Speak your question aloud (Speech-to-Text + Semantic)
            </Text>
          </TouchableOpacity>
        </View>

        {/* Suggested Natural Queries */}
        <SectionHeader
          title="Try Asking"
          subtitle="Tap any example to test semantic retrieval"
        />
        <View style={styles.examplesWrap}>
          {EXAMPLE_QUERIES.map((example) => (
            <TouchableOpacity
              key={example}
              style={styles.exampleChip}
              onPress={() => {
                setQuery(example);
                runTextSearch(example);
              }}
            >
              <Ionicons name="chatbubble-ellipses-outline" size={14} color={COLORS.primary} />
              <Text style={styles.exampleText}>{example}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 110 },
  searchCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.lg,
    ...SHADOWS.sm,
  },
  cardTitle: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary },
  cardSub: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    marginTop: 2,
    marginBottom: SPACING.md,
  },
  inputRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.background,
    borderWidth: 1.5,
    borderColor: COLORS.primarySoft,
    borderRadius: RADIUS.md,
    paddingHorizontal: SPACING.md,
    minHeight: 50,
    marginBottom: SPACING.md,
  },
  input: {
    flex: 1,
    ...TYPOGRAPHY.bodyMedium,
    color: COLORS.textPrimary,
  },
  docToggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: SPACING.md,
    gap: SPACING.sm,
  },
  docToggleLabel: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  docToggleSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  modesRow: { flexDirection: 'row', gap: SPACING.md, marginBottom: SPACING.lg },
  modeCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    ...SHADOWS.sm,
  },
  modeIcon: {
    width: 48,
    height: 48,
    borderRadius: RADIUS.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.md,
  },
  modeTitle: { ...TYPOGRAPHY.h3, color: COLORS.textPrimary },
  modeSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 4 },
  examplesWrap: { gap: SPACING.sm },
  exampleChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.surface,
    paddingHorizontal: SPACING.md,
    paddingVertical: 12,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  exampleText: { ...TYPOGRAPHY.bodyMedium, color: COLORS.textPrimary },
});
