import { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import {
  AppButton,
  AppInput,
  EmptyState,
  LocationTreeNode,
  ScreenHeader,
} from '../../components';
import { useHousehold } from '../../context/HouseholdContext';
import { useToast } from '../../context/ToastContext';
import { AppStackParamList } from '../../navigation/types';
import { getApiService } from '../../services';
import { Location, LocationType } from '../../types/api';
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from '../../utils/theme';

type Props = NativeStackScreenProps<AppStackParamList, 'LocationSelection'>;

const LOCATION_TYPES: LocationType[] = [
  'room',
  'furniture',
  'shelf',
  'drawer',
  'box',
  'other',
];

export const LocationSelectionScreen: React.FC<Props> = ({ navigation, route }) => {
  const { mode, selectedLocationId, returnTo, draftPayload, objectIdToMove } =
    route.params;
  const { activeHousehold, canEditInventory, bumpInventoryRevision } = useHousehold();
  const { showToast } = useToast();

  const [tree, setTree] = useState<Location[]>([]);
  const [loading, setLoading] = useState(true);
  const [picked, setPicked] = useState<Location | null>(null);

  // Create / Edit modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingLoc, setEditingLoc] = useState<Location | null>(null);
  const [parentLoc, setParentLoc] = useState<Location | null>(null);
  const [locName, setLocName] = useState('');
  const [locType, setLocType] = useState<LocationType>('shelf');
  const [locDesc, setLocDesc] = useState('');
  const [saving, setSaving] = useState(false);

  const loadLocations = useCallback(async () => {
    if (!activeHousehold) return;
    setLoading(true);
    try {
      const data = await getApiService().getLocationHierarchy(activeHousehold.id);
      setTree(data);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load locations', 'error');
    } finally {
      setLoading(false);
    }
  }, [activeHousehold, showToast]);

  useEffect(() => {
    loadLocations();
  }, [loadLocations]);

  const openCreateModal = (parent: Location | null) => {
    setEditingLoc(null);
    setParentLoc(parent);
    setLocName('');
    setLocDesc('');
    setLocType(parent ? 'shelf' : 'room');
    setModalOpen(true);
  };

  const openEditModal = (loc: Location) => {
    setEditingLoc(loc);
    setParentLoc(null);
    setLocName(loc.name);
    setLocDesc(loc.description ?? '');
    setLocType(loc.location_type);
    setModalOpen(true);
  };

  const handleSaveLocation = async () => {
    if (!activeHousehold) return;
    if (!locName.trim()) {
      showToast('Location name is required.', 'warning');
      return;
    }
    setSaving(true);
    try {
      if (editingLoc) {
        await getApiService().updateLocation(editingLoc.id, {
          name: locName.trim(),
          location_type: locType,
          description: locDesc.trim(),
        });
        showToast('Location updated', 'success');
      } else {
        await getApiService().createLocation({
          household_id: activeHousehold.id,
          parent_id: parentLoc?.id ?? tree[0]?.id ?? null,
          name: locName.trim(),
          location_type: locType,
          description: locDesc.trim(),
        });
        showToast('Location added to hierarchy', 'success');
      }
      setModalOpen(false);
      bumpInventoryRevision();
      await loadLocations();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not save location', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteLocation = (loc: Location) => {
    Alert.alert(
      'Delete Location',
      `Delete "${loc.full_path}"? Only empty locations without sub-locations can be deleted.`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: async () => {
            try {
              await getApiService().deleteLocation(loc.id);
              showToast('Location deleted', 'info');
              bumpInventoryRevision();
              await loadLocations();
            } catch (err) {
              showToast(
                err instanceof Error ? err.message : 'Delete failed',
                'error'
              );
            }
          },
        },
      ]
    );
  };

  const handleConfirmSelection = async () => {
    if (!picked) {
      showToast('Tap a storage location to select it.', 'warning');
      return;
    }

    if (returnTo === 'ObjectConfirmation' && draftPayload) {
      navigation.navigate('ObjectConfirmation', {
        ...draftPayload,
        selectedLocationId: picked.id,
        selectedLocationPath: picked.full_path,
      });
      return;
    }

    if (returnTo === 'StorageComparison') {
      navigation.navigate('StorageComparison', {
        locationId: picked.id,
        locationPath: picked.full_path,
      });
      return;
    }

    if (returnTo === 'ObjectDetails' && objectIdToMove) {
      try {
        await getApiService().reportObjectMoved(
          objectIdToMove,
          `Moved to ${picked.full_path}`,
          picked.id
        );
        bumpInventoryRevision();
        showToast(`Moved item to ${picked.name}`, 'success');
        navigation.goBack();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Move failed', 'error');
      }
      return;
    }

    navigation.goBack();
  };

  return (
    <View style={styles.screen}>
      <ScreenHeader
        title={mode === 'select' ? 'Select Storage Location' : 'Storage Hierarchy'}
        subtitle={
          mode === 'select'
            ? 'Choose the exact room, shelf, or drawer'
            : 'Rooms, cupboards, shelves & drawers'
        }
        onBack={() => navigation.goBack()}
        rightIcon={canEditInventory ? 'add' : undefined}
        rightLabel={canEditInventory ? 'Add' : undefined}
        onRightPress={canEditInventory ? () => openCreateModal(tree[0] ?? null) : undefined}
      />

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : tree.length === 0 ? (
        <EmptyState
          icon="layers-outline"
          title="No storage locations yet"
          message="Create your first room, cupboard, or shelf to organize household objects."
          actionLabel="Create Root Location"
          onAction={() => openCreateModal(null)}
        />
      ) : (
        <ScrollView contentContainerStyle={styles.content}>
          {tree.map((root) => (
            <LocationTreeNode
              key={root.id}
              node={root}
              selectedId={picked?.id ?? selectedLocationId}
              selectable={mode === 'select'}
              canEdit={canEditInventory}
              onSelect={mode === 'select' ? (loc) => setPicked(loc) : undefined}
              onAddChild={openCreateModal}
              onEdit={openEditModal}
              onDelete={handleDeleteLocation}
              onCompare={(loc) =>
                navigation.navigate('StorageComparison', {
                  locationId: loc.id,
                  locationPath: loc.full_path,
                })
              }
            />
          ))}
        </ScrollView>
      )}

      {mode === 'select' && (
        <View style={styles.footerBar}>
          <View style={{ flex: 1 }}>
            <Text style={styles.footerLabel}>Selected Location</Text>
            <Text style={styles.footerPath} numberOfLines={1}>
              {picked?.full_path ?? 'Tap any location above'}
            </Text>
          </View>
          <AppButton
            title="Confirm"
            onPress={handleConfirmSelection}
            disabled={!picked}
          />
        </View>
      )}

      {/* Create / Edit Location Modal */}
      <Modal visible={modalOpen} transparent animationType="fade">
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>
              {editingLoc ? 'Edit Location' : 'Add Storage Location'}
            </Text>
            {parentLoc && !editingLoc && (
              <Text style={styles.parentInfo}>
                Inside: {parentLoc.full_path}
              </Text>
            )}

            <AppInput
              label="Location Name *"
              placeholder="e.g., Top Shelf, Drawer 1, Kitchen"
              value={locName}
              onChangeText={setLocName}
            />

            <Text style={styles.typeLabel}>Location Type</Text>
            <View style={styles.typeWrap}>
              {LOCATION_TYPES.map((t) => (
                <TouchableOpacity
                  key={t}
                  onPress={() => setLocType(t)}
                  style={[styles.typeChip, locType === t && styles.typeChipActive]}
                >
                  <Text
                    style={[
                      styles.typeChipText,
                      locType === t && styles.typeChipTextActive,
                    ]}
                  >
                    {t}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            <AppInput
              label="Description (Optional)"
              placeholder="What do you usually store here?"
              value={locDesc}
              onChangeText={setLocDesc}
            />

            <View style={styles.modalBtns}>
              <AppButton
                title="Cancel"
                variant="outline"
                onPress={() => setModalOpen(false)}
                style={{ flex: 1 }}
              />
              <AppButton
                title={editingLoc ? 'Save Changes' : 'Create'}
                onPress={handleSaveLocation}
                loading={saving}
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
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  content: { padding: SPACING.lg, paddingBottom: 110 },
  footerBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    backgroundColor: COLORS.surface,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderTopWidth: 1,
    borderColor: COLORS.border,
  },
  footerLabel: { ...TYPOGRAPHY.micro, color: COLORS.textMuted },
  footerPath: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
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
  modalTitle: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary, marginBottom: 4 },
  parentInfo: {
    ...TYPOGRAPHY.caption,
    color: COLORS.primary,
    marginBottom: SPACING.md,
  },
  typeLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    color: COLORS.textSecondary,
    marginBottom: 6,
  },
  typeWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: SPACING.md,
  },
  typeChip: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.surfaceSubtle,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  typeChipActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  typeChipText: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    textTransform: 'capitalize',
  },
  typeChipTextActive: { color: COLORS.white },
  modalBtns: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.sm },
});
