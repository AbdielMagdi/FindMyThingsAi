import { Ionicons } from '@expo/vector-icons';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import {
  Modal,
  Platform,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useImagePicker } from '../hooks/useImagePicker';
import { HomeDashboardScreen } from '../screens/dashboard/HomeDashboardScreen';
import { InventoryScreen } from '../screens/inventory/InventoryScreen';
import { UserProfileScreen } from '../screens/profile/UserProfileScreen';
import { SearchScreen } from '../screens/search/SearchScreen';
import { COLORS, RADIUS, SHADOWS, SPACING, TYPOGRAPHY } from '../utils/theme';
import { AppStackParamList, MainTabParamList } from './types';

const Tab = createBottomTabNavigator<MainTabParamList>();

const AddTabPlaceholder: React.FC = () => <View style={{ flex: 1 }} />;

export const MainTabNavigator: React.FC = () => {
  const rootNav = useNavigation<NativeStackNavigationProp<AppStackParamList>>();
  const { pickFromGallery } = useImagePicker();
  const [addSheetOpen, setAddSheetOpen] = useState(false);

  const handleGalleryUpload = async () => {
    setAddSheetOpen(false);
    const picked = await pickFromGallery();
    if (picked) {
      rootNav.navigate('ImagePreview', {
        imageUri: picked.uri,
        purpose: 'register',
      });
    }
  };

  return (
    <>
      <Tab.Navigator
        screenOptions={{
          headerShown: false,
          tabBarActiveTintColor: COLORS.primary,
          tabBarInactiveTintColor: COLORS.textMuted,
          tabBarStyle: styles.tabBar,
          tabBarLabelStyle: styles.tabLabel,
        }}
      >
        <Tab.Screen
          name="HomeTab"
          component={HomeDashboardScreen}
          options={{
            title: 'Home',
            tabBarIcon: ({ color, focused }) => (
              <Ionicons
                name={focused ? 'home' : 'home-outline'}
                size={22}
                color={color}
              />
            ),
          }}
        />

        <Tab.Screen
          name="InventoryTab"
          component={InventoryScreen}
          options={{
            title: 'Inventory',
            tabBarIcon: ({ color, focused }) => (
              <Ionicons
                name={focused ? 'cube' : 'cube-outline'}
                size={22}
                color={color}
              />
            ),
          }}
        />

        <Tab.Screen
          name="AddTab"
          component={AddTabPlaceholder}
          listeners={{
            tabPress: (e) => {
              e.preventDefault();
              setAddSheetOpen(true);
            },
          }}
          options={{
            title: 'Add',
            tabBarLabel: () => null,
            tabBarIcon: () => (
              <View style={styles.addBtn}>
                <Ionicons name="add" size={28} color={COLORS.white} />
              </View>
            ),
          }}
        />

        <Tab.Screen
          name="SearchTab"
          component={SearchScreen}
          options={{
            title: 'Search',
            tabBarIcon: ({ color, focused }) => (
              <Ionicons
                name={focused ? 'search' : 'search-outline'}
                size={22}
                color={color}
              />
            ),
          }}
        />

        <Tab.Screen
          name="ProfileTab"
          component={UserProfileScreen}
          options={{
            title: 'Profile',
            tabBarIcon: ({ color, focused }) => (
              <Ionicons
                name={focused ? 'person' : 'person-outline'}
                size={22}
                color={color}
              />
            ),
          }}
        />
      </Tab.Navigator>

      {/* Quick Add Action Sheet */}
      <Modal
        visible={addSheetOpen}
        transparent
        animationType="slide"
        onRequestClose={() => setAddSheetOpen(false)}
      >
        <TouchableOpacity
          style={styles.sheetBackdrop}
          activeOpacity={1}
          onPress={() => setAddSheetOpen(false)}
        >
          <View style={styles.sheetCard}>
            <View style={styles.sheetHandle} />
            <Text style={styles.sheetTitle}>Add to Inventory</Text>
            <Text style={styles.sheetSub}>
              Register belongings visually with YOLO or add an item manually.
            </Text>

            <TouchableOpacity
              style={styles.sheetAction}
              onPress={() => {
                setAddSheetOpen(false);
                rootNav.navigate('CameraCapture', { purpose: 'register' });
              }}
            >
              <View style={[styles.sheetIcon, { backgroundColor: COLORS.primaryLight }]}>
                <Ionicons name="camera" size={22} color={COLORS.primary} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.sheetActionTitle}>Camera Scan (YOLO Detection)</Text>
                <Text style={styles.sheetActionSub}>
                  Photograph a cupboard, drawer, or individual item
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.sheetAction}
              onPress={handleGalleryUpload}
            >
              <View style={[styles.sheetIcon, { backgroundColor: COLORS.accentLight }]}>
                <Ionicons name="images" size={22} color={COLORS.accent} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.sheetActionTitle}>Upload Photo from Gallery</Text>
                <Text style={styles.sheetActionSub}>
                  Detect objects or run EasyOCR on documents & bills
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.sheetAction}
              onPress={() => {
                setAddSheetOpen(false);
                rootNav.navigate('ObjectConfirmation', {
                  isManual: true,
                  draftItems: [
                    {
                      tempId: `manual-${Date.now()}`,
                      name: '',
                      category: 'Electronics',
                    },
                  ],
                });
              }}
            >
              <View style={[styles.sheetIcon, { backgroundColor: COLORS.successBg }]}>
                <Ionicons name="create" size={22} color={COLORS.success} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.sheetActionTitle}>Manual Object Registration</Text>
                <Text style={styles.sheetActionSub}>
                  Type object details & assign a confirmed storage location
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.sheetAction}
              onPress={() => {
                setAddSheetOpen(false);
                rootNav.navigate('StorageComparison', {});
              }}
            >
              <View style={[styles.sheetIcon, { backgroundColor: COLORS.warningBg }]}>
                <Ionicons name="git-compare" size={22} color={COLORS.warning} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.sheetActionTitle}>Compare Storage Scan</Text>
                <Text style={styles.sheetActionSub}>
                  Detect newly added, missing, or moved items in a location
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>
          </View>
        </TouchableOpacity>
      </Modal>
    </>
  );
};

const styles = StyleSheet.create({
  tabBar: {
    height: Platform.OS === 'ios' ? 84 : 66,
    paddingTop: 6,
    paddingBottom: Platform.OS === 'ios' ? 24 : 8,
    backgroundColor: COLORS.surface,
    borderTopColor: COLORS.border,
    borderTopWidth: 1,
  },
  tabLabel: {
    fontSize: 11,
    fontWeight: '600',
  },
  addBtn: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Platform.OS === 'ios' ? 10 : 18,
    ...SHADOWS.lg,
  },
  sheetBackdrop: {
    flex: 1,
    backgroundColor: COLORS.overlay,
    justifyContent: 'flex-end',
  },
  sheetCard: {
    backgroundColor: COLORS.surface,
    borderTopLeftRadius: RADIUS.xl,
    borderTopRightRadius: RADIUS.xl,
    padding: SPACING.xl,
    paddingBottom: SPACING.xxxl,
    gap: SPACING.sm,
  },
  sheetHandle: {
    width: 42,
    height: 4,
    borderRadius: 2,
    backgroundColor: COLORS.borderStrong,
    alignSelf: 'center',
    marginBottom: SPACING.sm,
  },
  sheetTitle: { ...TYPOGRAPHY.h2, color: COLORS.textPrimary },
  sheetSub: {
    ...TYPOGRAPHY.caption,
    color: COLORS.textSecondary,
    marginBottom: SPACING.sm,
  },
  sheetAction: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    padding: SPACING.md,
    borderRadius: RADIUS.lg,
    backgroundColor: COLORS.background,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  sheetIcon: {
    width: 44,
    height: 44,
    borderRadius: RADIUS.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sheetActionTitle: { ...TYPOGRAPHY.bodySemibold, color: COLORS.textPrimary },
  sheetActionSub: { ...TYPOGRAPHY.caption, color: COLORS.textSecondary, marginTop: 1 },
});
