import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React from 'react';
import {
  Image,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { EmptyState, ObjectCard, ScreenHeader, SectionHeader } from '../../components';
import { AppStackParamList } from '../../navigation/types';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'SearchResults'>;

export const SearchResultsScreen: React.FC<Props> = ({ navigation, route }) => {
  const { searchResponse, referenceImageUri } = route.params;

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Search Results"
        subtitle={`${searchResponse.total_results} match${searchResponse.total_results === 1 ? '' : 'es'} · ${searchResponse.query_type.toUpperCase()}`}
        onBack={() => navigation.goBack()}
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Query Context Header */}
        <View style={styles.queryCard}>
          {referenceImageUri ? (
            <Image source={{ uri: referenceImageUri }} style={styles.refThumb} />
          ) : (
            <View style={styles.queryIcon}>
              <Ionicons
                name={
                  searchResponse.query_type === 'voice'
                    ? 'mic'
                    : searchResponse.query_type === 'image'
                      ? 'image'
                      : 'search'
                }
                size={20}
                color={COLORS.primary}
              />
            </View>
          )}
          <View style={{ flex: 1 }}>
            <Text style={styles.queryLabel}>
              {searchResponse.query_type === 'voice'
                ? 'TRANSCRIBED VOICE QUERY'
                : searchResponse.query_type === 'image'
                  ? 'CLIP VISUAL SIMILARITY QUERY'
                  : 'SEMANTIC + KEYWORD QUERY'}
            </Text>
            <Text style={styles.queryText}>
              "{searchResponse.transcribed_text || searchResponse.query_text}"
            </Text>
          </View>
        </View>

        {/* Results List */}
        {searchResponse.results.length === 0 ? (
          <EmptyState
            icon="search-outline"
            title="No matching items found"
            message="Try phrasing your query differently, searching by reference photo, or registering this item first."
            actionLabel="Try Another Search"
            onAction={() => navigation.goBack()}
          />
        ) : (
          searchResponse.results.map((res) => (
            <ObjectCard
              key={res.object.id}
              item={res.object}
              relevanceScore={res.relevance_score}
              matchType={res.match_type}
              matchedSnippet={res.matched_snippet}
              onPress={() =>
                navigation.navigate('ObjectDetails', { objectId: res.object.id })
              }
            />
          ))
        )}

        {/* Evidence-based Related Recommendations (Module 7) */}
        {searchResponse.recommendations.length > 0 && (
          <View style={styles.recSection}>
            <SectionHeader
              title="Related Objects You May Need"
              subtitle="Based on co-storage & past search patterns"
              actionLabel="All"
              onAction={() =>
                navigation.navigate('Recommendations', {
                  objectId: searchResponse.results[0]?.object.id,
                  objectName: searchResponse.results[0]?.object.name,
                })
              }
            />
            {searchResponse.recommendations.map((rec) => (
              <TouchableOpacity
                key={rec.id}
                onPress={() =>
                  navigation.navigate('ObjectDetails', {
                    objectId: rec.related_object.id,
                  })
                }
                style={styles.recCard}
              >
                <View style={styles.recIcon}>
                  <Ionicons name="sparkles-outline" size={18} color={COLORS.primary} />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.recTitle}>{rec.related_object.name}</Text>
                  <Text style={styles.recLoc} numberOfLines={1}>
                    {rec.related_object.location_path}
                  </Text>
                  <Text style={styles.recReason}>{rec.reason}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
              </TouchableOpacity>
            ))}
          </View>
        )}
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 44 },
  queryCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.lg,
  },
  refThumb: { width: 52, height: 52, borderRadius: RADIUS.sm },
  queryIcon: {
    width: 44,
    height: 44,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  queryLabel: { ...TYPOGRAPHY.micro, color: COLORS.textMuted },
  queryText: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary, marginTop: 2 },
  recSection: { marginTop: SPACING.md },
  recCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.sm,
  },
  recIcon: {
    width: 36,
    height: 36,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  recTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  recLoc: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  recReason: { fontSize: 11, color: COLORS.primary, marginTop: 2 },
});
