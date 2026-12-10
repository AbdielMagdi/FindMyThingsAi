import { Ionicons } from '@expo/vector-icons';
import { BottomTabNavigationProp } from '@react-navigation/bottom-tabs';
import { CompositeNavigationProp, useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import React, { useEffect, useState } from 'react';
import {
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, AppInput, ScreenHeader } from '../../components';
import { useAppConfig } from '../../context/AppConfigContext';
import { useAuth } from '../../context/AuthContext';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList, MainTabParamList } from '../../navigation/types';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type ProfileNav = CompositeNavigationProp<
  BottomTabNavigationProp<MainTabParamList, 'ProfileTab'>,
  NativeStackNavigationProp<AppStackParamList>
>;

export const UserProfileScreen: React.FC = () => {
  const navigation = useNavigation<ProfileNav>();
  const { user, updateProfile, logout } = useAuth();
  const { activeHousehold, currentUserRole } = useHousehold();
  const { useMockApi } = useAppConfig();
  const { showToast } = useToast();

  const [editOpen, setEditOpen] = useState(false);
  const [logoutModalOpen, setLogoutModalOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [nameInput, setNameInput] = useState(user?.full_name ?? '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setNameInput(user?.full_name ?? '');
  }, [user?.full_name]);

  const handleSaveName = async () => {
    if (!nameInput.trim()) {
      showToast('Name cannot be empty.', 'warning');
      return;
    }
    setSaving(true);
    try {
      await updateProfile({ full_name: nameInput.trim() });
      setEditOpen(false);
      showToast('Profile updated!', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = () => {
    setLogoutModalOpen(true);
  };

  const confirmLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      setLogoutModalOpen(false);
      showToast('Signed out successfully', 'info');
    } finally {
      setSigningOut(false);
    }
  };

  const menuItems: Array<{
    icon: keyof typeof Ionicons.glyphMap;
    title: string;
    subtitle: string;
    onPress: () => void;
  }> = [
    {
      icon: 'people-outline',
      title: 'Household Management',
      subtitle: `${activeHousehold?.name ?? 'None selected'} · Role: ${currentUserRole.toUpperCase()}`,
      onPress: () => navigation.navigate('HouseholdManagement'),
    },
    {
      icon: 'layers-outline',
      title: 'Storage Location Hierarchy',
      subtitle: 'Manage rooms, cupboards, shelves & drawers',
      onPress: () => navigation.navigate('LocationSelection', { mode: 'manage' }),
    },
    {
      icon: 'git-compare-outline',
      title: 'Visual Storage Comparison',
      subtitle: 'Detect added, missing & moved items via shelf scans',
      onPress: () => navigation.navigate('StorageComparison', {}),
    },
    {
      icon: 'sparkles-outline',
      title: 'Related Object Recommendations',
      subtitle: 'View co-stored & co-searched item bundles',
      onPress: () => navigation.navigate('Recommendations', {}),
    },
    {
      icon: 'settings-outline',
      title: 'Settings & FastAPI Backend',
      subtitle: useMockApi
        ? 'Currently in UI Mock Mode · Tap to configure backend'
        : 'Connected to Live FastAPI Backend',
      onPress: () => navigation.navigate('Settings'),
    },
  ];

  const initials = (user?.full_name || 'FM')
    .split(' ')
    .map((s) => s[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Profile"
        rightIcon="settings-outline"
        onRightPress={() => navigation.navigate('Settings')}
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* User Profile Card */}
        <View style={styles.profileCard}>
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>{initials}</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.name}>{user?.full_name ?? 'User'}</Text>
            <Text style={styles.email}>{user?.email ?? ''}</Text>
            <View style={styles.roleBadge}>
              <Text style={styles.roleText}>
                {activeHousehold
                  ? `${currentUserRole.toUpperCase()} · ${activeHousehold.name}`
                  : 'No Household Selected'}
              </Text>
            </View>
          </View>
          <TouchableOpacity
            onPress={() => {
              setNameInput(user?.full_name ?? '');
              setEditOpen(true);
            }}
            style={styles.editBtn}
          >
            <Ionicons name="create-outline" size={18} color={COLORS.primary} />
          </TouchableOpacity>
        </View>

        {/* Navigation List */}
        <View style={styles.menuCard}>
          {menuItems.map((item, idx) => (
            <TouchableOpacity
              key={item.title}
              onPress={item.onPress}
              style={[
                styles.menuRow,
                idx < menuItems.length - 1 && styles.menuDivider,
              ]}
            >
              <View style={styles.menuIcon}>
                <Ionicons name={item.icon} size={20} color={COLORS.primary} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.menuTitle}>{item.title}</Text>
                <Text style={styles.menuSub} numberOfLines={1}>
                  {item.subtitle}
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>
          ))}
        </View>

        <AppButton
          title="Sign Out"
          icon="log-out-outline"
          variant="outline"
          onPress={handleLogout}
          fullWidth
          style={{ marginTop: SPACING.md }}
        />
      </ScrollView>

      {/* Edit Name Modal */}
      <Modal
        visible={editOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setEditOpen(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Update Display Name</Text>
            <AppInput
              label="Full Name"
              value={nameInput}
              onChangeText={setNameInput}
            />
            <View style={styles.modalBtns}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setEditOpen(false)}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Save"
                onPress={handleSaveName}
                loading={saving}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        </View>
      </Modal>

      {/* Sign Out Confirmation Modal (Cross-platform: Web, iOS, Android) */}
      <Modal
        visible={logoutModalOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setLogoutModalOpen(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Sign Out</Text>
            <Text style={styles.modalBody}>
              Sign out of {user?.email ?? 'your account'}? Your authentication token and
              active household selection will be cleared so you can safely switch users.
            </Text>
            <View style={styles.modalBtns}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setLogoutModalOpen(false)}
                disabled={signingOut}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Sign Out"
                variant="danger"
                onPress={confirmLogout}
                loading={signingOut}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
};

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: SPACING.lg, paddingBottom: 110 },
  profileCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    padding: SPACING.lg,
    borderRadius: RADIUS.xl,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.lg,
    ...SHADOWS.sm,
  },
  avatar: {
    width: 58,
    height: 58,
    borderRadius: 29,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { color: COLORS.white, fontSize: 20, fontWeight: '700' },
  name: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary },
  email: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 1 },
  roleBadge: {
    alignSelf: 'flex-start',
    marginTop: 6,
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.full,
  },
  roleText: { fontSize: 10, fontWeight: '700', color: COLORS.primary },
  editBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    borderWidth: 1,
    borderColor: COLORS.border,
    overflow: 'hidden',
    ...SHADOWS.sm,
  },
  menuRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    padding: SPACING.md,
  },
  menuDivider: {
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  menuIcon: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  menuSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 1 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: COLORS.overlay,
    justifyContent: 'center',
    alignItems: 'center',
    padding: SPACING.xl,
  },
  modalCard: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.xl,
    padding: SPACING.xl,
  },
  modalTitle: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary, marginBottom: SPACING.md },
  modalBody: {
    ...TYPOGRAPHY.body,
    color: COLORS.textSecondary,
    marginBottom: SPACING.lg,
    lineHeight: 20,
  },
  modalBtns: { flexDirection: 'row', gap: SPACING.sm },
});
