import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback, useState } from 'react';
import {
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { AppButton, AppInput, EmptyState, ScreenHeader, SectionHeader } from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { HouseholdRole } from '../../types/api';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../../utils/theme';
import { isValidEmail, validateRequired } from '../../utils/validation';

type Props = NativeStackScreenProps<AppStackParamList, 'HouseholdManagement'>;

const ROLES: HouseholdRole[] = ['admin', 'member', 'viewer'];

export const HouseholdManagementScreen: React.FC<Props> = ({ navigation }) => {
  const {
    households,
    activeHousehold,
    members,
    currentUserRole,
    canManageMembers,
    selectHousehold,
    createHousehold,
    joinHousehold,
    refreshHouseholds,
  } = useHousehold();
  const { showToast } = useToast();

  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [joinModalOpen, setJoinModalOpen] = useState(false);
  const [hhName, setHhName] = useState('');
  const [hhDesc, setHhDesc] = useState('');
  const [joinCode, setJoinCode] = useState('');

  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<HouseholdRole>('member');
  const [busy, setBusy] = useState(false);
  const [memberToRemove, setMemberToRemove] = useState<{
    id: string;
    name: string;
  } | null>(null);

  useFocusEffect(
    useCallback(() => {
      refreshHouseholds();
    }, [refreshHouseholds])
  );

  const handleCreateHousehold = async () => {
    const err = validateRequired(hhName, 'Household name');
    if (err) {
      showToast(err, 'warning');
      return;
    }
    setBusy(true);
    try {
      await createHousehold(hhName.trim(), hhDesc.trim() || undefined);
      setHhName('');
      setHhDesc('');
      setCreateModalOpen(false);
      showToast('Household created and selected!', 'success');
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Could not create household', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleJoinHousehold = async () => {
    if (!joinCode.trim()) {
      showToast('Enter an invite code first.', 'warning');
      return;
    }
    setBusy(true);
    try {
      await joinHousehold(joinCode.trim());
      setJoinCode('');
      setJoinModalOpen(false);
      showToast('Joined household successfully!', 'success');
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Invalid invite code', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleInviteMember = async () => {
    if (!activeHousehold) return;
    if (!isValidEmail(inviteEmail)) {
      showToast('Please enter a valid email address.', 'warning');
      return;
    }
    setBusy(true);
    try {
      await getApiService().inviteHouseholdMember(activeHousehold.id, {
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteEmail('');
      await refreshHouseholds();
      showToast('Household member invited!', 'success');
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Invite failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleChangeRole = async (memberId: string, nextRole: HouseholdRole) => {
    if (!activeHousehold) return;
    try {
      await getApiService().updateMemberRole(activeHousehold.id, memberId, nextRole);
      await refreshHouseholds();
      showToast(`Role updated to ${nextRole}`, 'success');
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Role update failed', 'error');
    }
  };

  const handleRemoveMember = (memberId: string, name: string) => {
    if (!activeHousehold) return;
    setMemberToRemove({ id: memberId, name });
  };

  const confirmRemoveMember = async () => {
    if (!activeHousehold || !memberToRemove) return;
    setBusy(true);
    try {
      await getApiService().removeHouseholdMember(
        activeHousehold.id,
        memberToRemove.id
      );
      await refreshHouseholds(activeHousehold.id);
      showToast(`${memberToRemove.name} removed`, 'info');
      setMemberToRemove(null);
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Remove failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title="Households"
        subtitle={`Your role: ${currentUserRole.toUpperCase()}`}
        onBack={() => navigation.goBack()}
        rightIcon="add"
        rightLabel="New"
        onRightPress={() => setCreateModalOpen(true)}
      />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Household Switcher */}
        <SectionHeader
          title="Your Households"
          actionLabel="Join by Code"
          onAction={() => setJoinModalOpen(true)}
        />
        {households.length === 0 && (
          <EmptyState
            icon="home-outline"
            title="No households yet"
            message="Create your own household or join an existing one with an invite code."
            actionLabel="Create Household"
            onAction={() => setCreateModalOpen(true)}
          />
        )}
        {households.map((hh) => {
          const isActive = hh.id === activeHousehold?.id;
          return (
            <TouchableOpacity
              key={hh.id}
              onPress={() => selectHousehold(hh.id)}
              style={[styles.hhCard, isActive && styles.hhCardActive]}
            >
              <View style={styles.hhLeft}>
                <View style={[styles.hhIcon, isActive && styles.hhIconActive]}>
                  <Ionicons
                    name="home"
                    size={20}
                    color={isActive ? COLORS.white : COLORS.primary}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.hhName}>{hh.name}</Text>
                  <Text style={styles.hhMeta}>
                    {hh.member_count} members · {hh.object_count} objects
                  </Text>
                  <Text style={styles.inviteCode}>Invite Code: {hh.invite_code}</Text>
                </View>
              </View>
              {isActive && (
                <Ionicons name="checkmark-circle" size={22} color={COLORS.primary} />
              )}
            </TouchableOpacity>
          );
        })}

        {/* Invite Member Form (RBAC protected) */}
        {activeHousehold && (
          <View style={styles.section}>
            <SectionHeader
              title={`Members of ${activeHousehold.name}`}
              subtitle="Role-based shared inventory access"
            />

            {canManageMembers ? (
              <View style={styles.inviteCard}>
                <AppInput
                  label="Invite Member by Email"
                  leftIcon="mail-outline"
                  placeholder="family.member@example.com"
                  autoCapitalize="none"
                  keyboardType="email-address"
                  value={inviteEmail}
                  onChangeText={setInviteEmail}
                />

                <Text style={styles.roleLabel}>Assign Role</Text>
                <View style={styles.roleRow}>
                  {ROLES.map((r) => (
                    <TouchableOpacity
                      key={r}
                      onPress={() => setInviteRole(r)}
                      style={[
                        styles.roleChip,
                        inviteRole === r && styles.roleChipActive,
                      ]}
                    >
                      <Text
                        style={[
                          styles.roleChipText,
                          inviteRole === r && styles.roleChipTextActive,
                        ]}
                      >
                        {r.toUpperCase()}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <AppButton
                  title="Send Invite"
                  icon="person-add-outline"
                  onPress={handleInviteMember}
                  loading={busy}
                  fullWidth
                />
              </View>
            ) : (
              <View style={styles.rbacNotice}>
                <Ionicons name="lock-closed-outline" size={16} color={COLORS.textSecondary} />
                <Text style={styles.rbacText}>
                  Only household Owners and Admins can invite or modify member roles.
                </Text>
              </View>
            )}

            {/* Members List */}
            {members.map((m) => (
              <View key={m.id} style={styles.memberCard}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>
                    {m.user.full_name.slice(0, 2).toUpperCase()}
                  </Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.memberName}>{m.user.full_name}</Text>
                  <Text style={styles.memberEmail}>{m.user.email}</Text>
                  <View style={styles.rolePill}>
                    <Text style={styles.rolePillText}>{m.role.toUpperCase()}</Text>
                  </View>
                </View>

                {canManageMembers && m.role !== 'owner' && (
                  <View style={styles.memberActions}>
                    <TouchableOpacity
                      onPress={() => {
                        const nextIdx = (ROLES.indexOf(m.role) + 1) % ROLES.length;
                        handleChangeRole(m.id, ROLES[nextIdx]);
                      }}
                      style={styles.smallIconBtn}
                    >
                      <Ionicons name="shield-outline" size={17} color={COLORS.primary} />
                    </TouchableOpacity>
                    <TouchableOpacity
                      onPress={() => handleRemoveMember(m.id, m.user.full_name)}
                      style={styles.smallIconBtn}
                    >
                      <Ionicons name="trash-outline" size={17} color={COLORS.danger} />
                    </TouchableOpacity>
                  </View>
                )}
              </View>
            ))}
          </View>
        )}
      </ScrollView>

      {/* Create Household Modal */}
      <Modal visible={createModalOpen} transparent animationType="fade">
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Create Household</Text>
            <AppInput
              label="Household Name"
              placeholder="e.g., Campus Dorm or Family Home"
              value={hhName}
              onChangeText={setHhName}
            />
            <AppInput
              label="Description (Optional)"
              placeholder="Short note about this space"
              value={hhDesc}
              onChangeText={setHhDesc}
            />
            <View style={styles.modalButtons}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setCreateModalOpen(false)}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Create"
                onPress={handleCreateHousehold}
                loading={busy}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        </View>
      </Modal>

      {/* Join Household Modal */}
      <Modal visible={joinModalOpen} transparent animationType="fade">
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Join Shared Household</Text>
            <AppInput
              label="Invite Code"
              placeholder="e.g., MAPLE-2026"
              autoCapitalize="characters"
              value={joinCode}
              onChangeText={setJoinCode}
            />
            <View style={styles.modalButtons}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setJoinModalOpen(false)}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Join"
                onPress={handleJoinHousehold}
                loading={busy}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        </View>
      </Modal>

      {/* Remove Member Confirmation Modal (Cross-platform: Web, iOS, Android) */}
      <Modal
        visible={Boolean(memberToRemove)}
        transparent
        animationType="fade"
        onRequestClose={() => setMemberToRemove(null)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Remove Member</Text>
            <Text style={styles.rbacText}>
              Remove {memberToRemove?.name} from {activeHousehold?.name}?
            </Text>
            <View style={styles.modalButtons}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setMemberToRemove(null)}
                style={{ flex: 1 }}
              />
              <AppButton
                title="Remove"
                variant="danger"
                onPress={confirmRemoveMember}
                loading={busy}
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
  content: { padding: SPACING.lg, paddingBottom: 40 },
  hhCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.sm,
    ...SHADOWS.sm,
  },
  hhCardActive: {
    borderColor: COLORS.primary,
    backgroundColor: COLORS.primaryLight,
  },
  hhLeft: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md, flex: 1 },
  hhIcon: {
    width: 42,
    height: 42,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  hhIconActive: { backgroundColor: COLORS.primary },
  hhName: { ...TYPOGRAPHY.h3, color: COLORS.textPrimary },
  hhMeta: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  inviteCode: { ...TYPOGRAPHY.micro, color: COLORS.primary, marginTop: 2 },
  section: { marginTop: SPACING.lg },
  inviteCard: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    padding: SPACING.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.md,
  },
  roleLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    color: COLORS.textSecondary,
    marginBottom: 6,
  },
  roleRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  roleChip: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
  },
  roleChipActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  roleChipText: { ...TYPOGRAPHY.micro, color: COLORS.textSecondary },
  roleChipTextActive: { color: COLORS.white },
  rbacNotice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    backgroundColor: COLORS.surfaceSubtle,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    marginBottom: SPACING.md,
  },
  rbacText: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, flex: 1 },
  memberCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.surface,
    padding: SPACING.md,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SPACING.sm,
    gap: SPACING.md,
  },
  avatar: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.navy,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { color: COLORS.white, fontWeight: '700', fontSize: 13 },
  memberName: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  memberEmail: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary },
  rolePill: {
    alignSelf: 'flex-start',
    marginTop: 4,
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: RADIUS.full,
  },
  rolePillText: { ...TYPOGRAPHY.micro, color: COLORS.primary },
  memberActions: { flexDirection: 'row', gap: 4 },
  smallIconBtn: {
    padding: 8,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.surfaceSubtle,
  },
  modalBackdrop: {
    flex: 1,
    backgroundColor: COLORS.overlay,
    alignItems: 'center',
    justifyContent: 'center',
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
  modalButtons: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.sm },
});
