import { Ionicons } from '@expo/vector-icons';
import { BottomTabNavigationProp } from '@react-navigation/bottom-tabs';
import {
  CompositeNavigationProp,
  RouteProp,
  useFocusEffect,
  useNavigation,
  useRoute,
} from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { EmptyState, ObjectCard, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useDebounce } from '../../hooks/useImagePicker';
import { AppStackParamList, MainTabParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { InventoryObject, OBJECT_CATEGORIES } from '../../types/api';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type InvNav = CompositeNavigationProp<
  BottomTabNavigationProp<MainTabParamList, 'InventoryTab'>,
  NativeStackNavigationProp<AppStackParamList>
>;

const FRESHNESS_FILTERS = [
  { key: 'all', label: 'All Status' },
  { key: 'recently_verified', label: 'Verified' },
  { key: 'needs_verification', label: 'Needs Verify' },
  { key: 'possibly_moved', label: 'Possibly Moved' },
  { key: 'outdated', label: 'Outdated' },
];

export const InventoryScreen: React.FC = () => {
  const navigation = useNavigation<InvNav>();
  const route = useRoute<RouteProp<MainTabParamList, 'InventoryTab'>>();
  const { activeHousehold, isLoading: householdLoading, inventoryRevision } = useHousehold();
  const { useMockApi } = useAppConfig();

  const [items, setItems] = useState<InventoryObject[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [searchText, setSearchText] = useState('');
  const debouncedSearch = useDebounce(searchText, 220);
  const [category, setCategory] = useState<string>('All');
  const [freshness, setFreshness] = useState<string>(
    route.params?.filterFreshness ?? 'all'
  );
  const [docsOnly, setDocsOnly] = useState(false);

  const fetchInventory = useCallback(
    async (isRefresh = false) => {
      if (!activeHousehold) {
        // Explicitly clear previous user's inventory items
        setItems([]);
        setError(null);
        setLoading(false);
        setRefreshing(false);
        return;
      }
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const list = await getApiService().getObjects({
          household_id: activeHousehold.id,
          location_id: route.params?.filterLocationId,
          category: category === 'All' ? undefined : category,
          freshness_status: freshness === 'all' ? undefined : freshness,
          documents_only: docsOnly,
          search: debouncedSearch || undefined,
        });
        setItems(list);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load inventory.');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [
      activeHousehold,
      category,
      freshness,
      docsOnly,
      debouncedSearch,
      route.params?.filterLocationId,
    ]
  );

  useFocusEffect(
    useCallback(() => {
      fetchInventory(false);
    }, [fetchInventory, inventoryRevision, useMockApi])
  );

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Inventory"
        subtitle={`${items.length} item${items.length === 1 ? '' : 's'} in ${activeHousehold?.name ?? 'Household'}`}
        rightIcon="layers-outline"
        rightLabel="Locations"
        onRightPress={() =>
          navigation.navigate('LocationSelection', { mode: 'manage' })
        }
        showModeIndicator
      />

      {/* Filter Header */}
      <View style={styles.filterBlock}>
        <View style={styles.searchRow}>
          <Ionicons name="search-outline" size={18} color={COLORS.textMuted} />
          <TextInput
            value={searchText}
            onChangeText={setSearchText}
            placeholder="Filter by name, tag, location, OCR..."
            placeholderTextColor={COLORS.textMuted}
            style={styles.searchInput}
          />
          {searchText.length > 0 && (
            <TouchableOpacity onPress={() => setSearchText('')}>
              <Ionicons name="close-circle" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>
          )}
        </View>

        {/* Freshness & Docs Row */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <View style={styles.chipRow}>
            <TouchableOpacity
              onPress={() => setDocsOnly((d) => !d)}
              style={[styles.chip, docsOnly && styles.chipAccent]}
            >
              <Ionicons
                name="document-text-outline"
                size={13}
                color={docsOnly ? COLORS.white : COLORS.accent}
              />
              <Text style={[styles.chipText, docsOnly && styles.chipTextActive]}>
                OCR Docs
              </Text>
            </TouchableOpacity>

            {FRESHNESS_FILTERS.map((f) => {
              const active = freshness === f.key;
              return (
                <TouchableOpacity
                  key={f.key}
                  onPress={() => setFreshness(f.key)}
                  style={[styles.chip, active && styles.chipActive]}
                >
                  <Text style={[styles.chipText, active && styles.chipTextActive]}>
                    {f.label}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </ScrollView>

        {/* Category Row */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <View style={styles.chipRow}>
            {['All', ...OBJECT_CATEGORIES].map((cat) => {
              const active = category === cat;
              return (
                <TouchableOpacity
                  key={cat}
                  onPress={() => setCategory(cat)}
                  style={[styles.catChip, active && styles.catChipActive]}
                >
                  <Text style={[styles.catText, active && styles.catTextActive]}>
                    {cat}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </ScrollView>
      </View>

      {(loading || householdLoading) && items.length === 0 ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : !activeHousehold ? (
        <EmptyState
          icon="home-outline"
          title="No household selected"
          message="Create or join a household first to view and manage your shared inventory."
          actionLabel="Open Households"
          onAction={() => navigation.navigate('HouseholdManagement')}
        />
      ) : error ? (
        <EmptyState
          icon="cloud-offline-outline"
          title="Could not load inventory"
          message={error}
          actionLabel="Retry"
          onAction={() => fetchInventory(false)}
          variant="error"
        />
      ) : (
        <FlatList
          data={items}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.list}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => fetchInventory(true)}
              tintColor={COLORS.primary}
            />
          }
          renderItem={({ item }) => (
            <ObjectCard
              item={item}
              onPress={() =>
                navigation.navigate('ObjectDetails', { objectId: item.id })
              }
            />
          )}
          ListEmptyComponent={
            <EmptyState
              icon="cube-outline"
              title="No matching items"
              message="Try clearing filters or register a new item by photographing a shelf or drawer."
              actionLabel="Register Item"
              onAction={() =>
                navigation.navigate('CameraCapture', { purpose: 'register' })
              }
            />
          }
        />
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  filterBlock: {
    backgroundColor: COLORS.surface,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    gap: SPACING.sm,
  },
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.surfaceSubtle,
    borderRadius: RADIUS.md,
    paddingHorizontal: SPACING.md,
    height: 42,
  },
  searchInput: {
    flex: 1,
    ...TYPOGRAPHY.body,
    color: COLORS.textPrimary,
  },
  chipRow: { flexDirection: 'row', gap: 8 },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.surfaceSubtle,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  chipActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  chipAccent: {
    backgroundColor: COLORS.accent,
    borderColor: COLORS.accent,
  },
  chipText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  chipTextActive: { color: COLORS.white },
  catChip: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.background,
  },
  catChipActive: { backgroundColor: COLORS.primaryLight },
  catText: { fontSize: 12, fontWeight: '600', color: COLORS.textSecondary },
  catTextActive: { color: COLORS.primary },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  list: { padding: SPACING.lg, paddingBottom: 110 },
});
