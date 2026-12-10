import { Ionicons } from '@expo/vector-icons';
import { CompositeNavigationProp, useFocusEffect, useNavigation } from '@react-navigation/native';
import { BottomTabNavigationProp } from '@react-navigation/bottom-tabs';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { LinearGradient } from 'expo-linear-gradient';
import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  EmptyState,
  FreshnessBadge,
  ObjectCard,
  SectionHeader,
  StatCard,
} from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useAuth } from '../../context/AuthContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList, MainTabParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { DashboardStats } from '../../types/api';
import { formatRelativeTime } from '../../utils/formatters';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type DashboardNav = CompositeNavigationProp<
  BottomTabNavigationProp<MainTabParamList, 'HomeTab'>,
  NativeStackNavigationProp<AppStackParamList>
>;

export const HomeDashboardScreen: React.FC = () => {
  const insets = useSafeAreaInsets();
  const navigation = useNavigation<DashboardNav>();
  const { user } = useAuth();
  const {
    activeHousehold,
    isLoading: householdLoading,
    error: householdError,
    inventoryRevision,
    bumpInventoryRevision,
    refreshHouseholds,
  } = useHousehold();
  const { useMockApi } = useAppConfig();
  const { showToast } = useToast();

  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async (isRefresh = false) => {
    if (!activeHousehold) {
      // Explicitly clear any previous user's dashboard stats
      setStats(null);
      setError(null);
      setLoading(false);
      setRefreshing(false);
      return;
    }
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const data = await getApiService().getDashboard(activeHousehold.id);
      setStats(data);
    } catch (err) {
      setStats(null);
      setError(err instanceof Error ? err.message : 'Unable to load dashboard.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [activeHousehold]);

  useFocusEffect(
    useCallback(() => {
      loadDashboard(false);
    }, [loadDashboard, inventoryRevision, useMockApi])
  );

  const handleQuickVerify = async (objectId: string, name: string) => {
    try {
      await getApiService().verifyObjectLocation(
        objectId,
        'Quick verified from Home Dashboard.'
      );
      showToast(`Confirmed "${name}" location`, 'success');
      bumpInventoryRevision();
      loadDashboard(true);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Verification failed', 'error');
    }
  };

  const firstName = user?.full_name?.split(' ')[0] ?? 'there';

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={{ paddingBottom: 110 }}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={() => loadDashboard(true)}
          tintColor={COLORS.primary}
        />
      }
    >
      {/* Hero Top Header */}
      <LinearGradient
        colors={['#0F172A', '#1E293B']}
        style={[styles.hero, { paddingTop: Math.max(insets.top, 16) + 8 }]}
      >
        <View style={styles.heroTop}>
          <View style={styles.heroTitleCol}>
            <Text style={styles.greeting}>Hello, {firstName}</Text>
            <TouchableOpacity
              onPress={() => navigation.navigate('HouseholdManagement')}
              style={styles.householdChip}
            >
              <Ionicons name="home-outline" size={14} color={COLORS.primarySoft} />
              <Text style={styles.householdText} numberOfLines={1}>
                {activeHousehold?.name ?? 'Set up Household'}
              </Text>
              <Ionicons name="chevron-down" size={14} color={COLORS.primarySoft} />
            </TouchableOpacity>
          </View>

          <TouchableOpacity
            onPress={() => navigation.navigate('Settings')}
            style={styles.settingsIconBtn}
            accessibilityLabel="Settings"
          >
            <Ionicons name="settings-outline" size={20} color={COLORS.white} />
          </TouchableOpacity>
        </View>

        {useMockApi && (
          <TouchableOpacity
            onPress={() => navigation.navigate('Settings')}
            style={styles.mockPill}
          >
            <Ionicons name="flask-outline" size={13} color="#FDE68A" />
            <Text style={styles.mockPillText}>
              UI Mock Mode · Tap to connect FastAPI backend
            </Text>
          </TouchableOpacity>
        )}

        {/* Quick Search Bar */}
        <View style={styles.searchBarRow}>
          <TouchableOpacity
            activeOpacity={0.85}
            onPress={() => navigation.navigate('SearchTab')}
            style={styles.searchBar}
          >
            <Ionicons name="search-outline" size={19} color={COLORS.textMuted} />
            <Text style={styles.searchPlaceholder}>
              Ask "Where is my charger?"...
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            onPress={() => navigation.navigate('ImageSearch', {})}
            style={styles.quickSearchIcon}
            accessibilityLabel="Image Search"
          >
            <Ionicons name="image-outline" size={20} color={COLORS.white} />
          </TouchableOpacity>

          <TouchableOpacity
            onPress={() => navigation.navigate('VoiceSearch')}
            style={styles.quickSearchIcon}
            accessibilityLabel="Voice Search"
          >
            <Ionicons name="mic-outline" size={20} color={COLORS.white} />
          </TouchableOpacity>
        </View>
      </LinearGradient>

      <View style={styles.body}>
        {/* Quick Actions Strip */}
        <View style={styles.actionRow}>
          <TouchableOpacity
            style={styles.primaryAction}
            onPress={() => navigation.navigate('CameraCapture', { purpose: 'register' })}
          >
            <Ionicons name="camera" size={20} color={COLORS.white} />
            <Text style={styles.primaryActionText}>Scan Shelf / Item</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.secondaryAction}
            onPress={() =>
              navigation.navigate('StorageComparison', {})
            }
          >
            <Ionicons name="git-compare-outline" size={19} color={COLORS.primary} />
            <Text style={styles.secondaryActionText}>Compare Diff</Text>
          </TouchableOpacity>
        </View>

        {(loading || householdLoading) && !stats ? (
          <View style={styles.loadingWrap}>
            <ActivityIndicator size="large" color={COLORS.primary} />
          </View>
        ) : !activeHousehold ? (
          <EmptyState
            icon="home-outline"
            title={householdError ? 'Could not load households' : 'Set up your household'}
            message={
              householdError
                ? householdError
                : 'Create a household or join one using an invite code to start cataloging and detecting items.'
            }
            actionLabel={householdError ? 'Retry' : 'Create or Join Household'}
            onAction={() =>
              householdError
                ? refreshHouseholds()
                : navigation.navigate('HouseholdManagement')
            }
            variant={householdError ? 'error' : 'default'}
          />
        ) : error ? (
          <EmptyState
            icon="cloud-offline-outline"
            title="Could not load dashboard"
            message={error}
            actionLabel="Retry"
            onAction={() => loadDashboard(false)}
            variant="error"
          />
        ) : stats ? (
          <>
            {/* KPI Stats */}
            <View style={styles.statsRow}>
              <StatCard
                label="Registered Objects"
                value={stats.total_objects}
                icon="cube-outline"
                tintColor={COLORS.primary}
                tintBg={COLORS.primaryLight}
                onPress={() => navigation.navigate('InventoryTab')}
              />
              <StatCard
                label="Storage Locations"
                value={stats.total_locations}
                icon="layers-outline"
                tintColor={COLORS.accent}
                tintBg={COLORS.accentLight}
                onPress={() =>
                  navigation.navigate('LocationSelection', { mode: 'manage' })
                }
              />
              <StatCard
                label="Needs Verify"
                value={stats.items_needing_verification}
                icon="time-outline"
                tintColor={COLORS.warning}
                tintBg={COLORS.warningBg}
                onPress={() =>
                  navigation.navigate('InventoryTab', {
                    filterFreshness: 'needs_verification',
                  })
                }
              />
            </View>

            {/* Items Requiring Location Verification */}
            {stats.verification_queue.length > 0 && (
              <View style={styles.section}>
                <SectionHeader
                  title="Needs Location Verification"
                  subtitle="Items not recently confirmed or possibly moved"
                  actionLabel="View All"
                  onAction={() => navigation.navigate('InventoryTab')}
                />
                {stats.verification_queue.slice(0, 3).map((item) => (
                  <View key={item.id} style={styles.verifyCard}>
                    <TouchableOpacity
                      style={styles.verifyInfo}
                      onPress={() =>
                        navigation.navigate('ObjectDetails', { objectId: item.id })
                      }
                    >
                      <View style={styles.verifyTop}>
                        <Text style={styles.verifyName} numberOfLines={1}>
                          {item.name}
                        </Text>
                        <FreshnessBadge freshness={item.freshness} compact />
                      </View>
                      <Text style={styles.verifyLoc} numberOfLines={1}>
                        Last seen: {item.location_path}
                      </Text>
                      <Text style={styles.verifyAge}>
                        Last confirmed {formatRelativeTime(item.last_verified_at)}
                      </Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      onPress={() => handleQuickVerify(item.id, item.name)}
                      style={styles.verifyBtn}
                    >
                      <Ionicons name="checkmark" size={16} color={COLORS.successText} />
                      <Text style={styles.verifyBtnText}>Still Here</Text>
                    </TouchableOpacity>
                  </View>
                ))}
              </View>
            )}

            {/* Recently Searched */}
            {stats.recent_searches.length > 0 && (
              <View style={styles.section}>
                <SectionHeader
                  title="Recently Searched"
                  actionLabel="Search"
                  onAction={() => navigation.navigate('SearchTab')}
                />
                <View style={styles.recentSearchList}>
                  {stats.recent_searches.map((ev) => (
                    <TouchableOpacity
                      key={ev.id}
                      style={styles.searchHistoryChip}
                      onPress={() =>
                        navigation.navigate('SearchTab', {
                          initialQuery: ev.query_text ?? undefined,
                        })
                      }
                    >
                      <Ionicons
                        name={
                          ev.query_type === 'voice'
                            ? 'mic-outline'
                            : ev.query_type === 'image'
                              ? 'image-outline'
                              : 'search-outline'
                        }
                        size={14}
                        color={COLORS.primary}
                      />
                      <Text style={styles.searchHistoryText} numberOfLines={1}>
                        {ev.query_text || 'Visual query'}
                      </Text>
                      <Text style={styles.searchHistoryCount}>
                        {ev.result_count} found
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            )}

            {/* Recently Added Objects */}
            <View style={styles.section}>
              <SectionHeader
                title="Recently Added Objects"
                actionLabel="Inventory"
                onAction={() => navigation.navigate('InventoryTab')}
              />
              {stats.recent_objects.length === 0 ? (
                <EmptyState
                  icon="camera-outline"
                  title="No items registered yet"
                  message="Scan a cupboard or drawer to automatically detect and catalog your household items."
                  actionLabel="Start First Scan"
                  onAction={() =>
                    navigation.navigate('CameraCapture', { purpose: 'register' })
                  }
                />
              ) : (
                stats.recent_objects.slice(0, 4).map((obj) => (
                  <ObjectCard
                    key={obj.id}
                    item={obj}
                    onPress={() =>
                      navigation.navigate('ObjectDetails', { objectId: obj.id })
                    }
                  />
                ))
              )}
            </View>

            {/* Quick Intelligence Shortcuts */}
            <View style={styles.intelRow}>
              <TouchableOpacity
                style={styles.intelCard}
                onPress={() => navigation.navigate('Recommendations', {})}
              >
                <Ionicons name="sparkles-outline" size={22} color={COLORS.primary} />
                <Text style={styles.intelTitle}>Related Items</Text>
                <Text style={styles.intelSub}>Co-stored & co-searched</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.intelCard}
                onPress={() =>
                  navigation.navigate('LocationSelection', { mode: 'manage' })
                }
              >
                <Ionicons name="git-network-outline" size={22} color={COLORS.accent} />
                <Text style={styles.intelTitle}>Location Tree</Text>
                <Text style={styles.intelSub}>Rooms, shelves & drawers</Text>
              </TouchableOpacity>
            </View>
          </>
        ) : null}
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  hero: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xl,
    borderBottomLeftRadius: RADIUS.xl,
    borderBottomRightRadius: RADIUS.xl,
  },
  heroTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: SPACING.md,
  },
  heroTitleCol: {
    flex: 1,
  },
  greeting: {
    ...TYPOGRAPHY.h1,
    color: COLORS.white,
  },
  householdChip: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: 5,
    marginTop: 4,
    backgroundColor: 'rgba(255,255,255,0.1)',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.full,
  },
  householdText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.primarySoft,
    maxWidth: 210,
  },
  settingsIconBtn: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.full,
    backgroundColor: 'rgba(255,255,255,0.12)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  mockPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(245, 158, 11, 0.2)',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
    marginBottom: SPACING.md,
  },
  mockPillText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#FDE68A',
  },
  searchBarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  searchBar: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.md,
    paddingHorizontal: SPACING.md,
    height: 46,
  },
  searchPlaceholder: {
    ...TYPOGRAPHY.body,
    color: COLORS.textMuted,
    flex: 1,
  },
  quickSearchIcon: {
    width: 46,
    height: 46,
    borderRadius: RADIUS.md,
    backgroundColor: 'rgba(79, 70, 229, 0.85)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  body: {
    padding: SPACING.lg,
  },
  actionRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.lg,
  },
  primaryAction: {
    flex: 1.3,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.primary,
    paddingVertical: 13,
    borderRadius: RADIUS.md,
    ...SHADOWS.sm,
  },
  primaryActionText: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.white,
  },
  secondaryAction: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SPACING.xs,
    backgroundColor: COLORS.primaryLight,
    paddingVertical: 13,
    borderRadius: RADIUS.md,
  },
  secondaryActionText: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.primary,
  },
  statsRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.lg,
  },
  loadingWrap: {
    paddingVertical: 60,
    alignItems: 'center',
  },
  section: {
    marginBottom: SPACING.lg,
  },
  verifyCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.md,
    padding: SPACING.md,
    marginBottom: SPACING.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: SPACING.sm,
  },
  verifyInfo: {
    flex: 1,
    gap: 2,
  },
  verifyTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  verifyName: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textPrimary,
    flexShrink: 1,
  },
  verifyLoc: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
  },
  verifyAge: {
    fontSize: 11,
    color: COLORS.textMuted,
  },
  verifyBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.successBg,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
  },
  verifyBtnText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.successText,
  },
  recentSearchList: {
    gap: SPACING.sm,
  },
  searchHistoryChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.surface,
    paddingHorizontal: SPACING.md,
    paddingVertical: 11,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  searchHistoryText: {
    ...TYPOGRAPHY.bodyMedium,
    color: COLORS.textPrimary,
    flex: 1,
  },
  searchHistoryCount: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textMuted,
  },
  intelRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  intelCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: 4,
    ...SHADOWS.sm,
  },
  intelTitle: {
    ...TYPOGRAPHY.bodySemibold,
    color: COLORS.textPrimary,
    marginTop: 4,
  },
  intelSub: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
  },
});
