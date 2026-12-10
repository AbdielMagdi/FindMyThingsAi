import { NavigationContainer, DefaultTheme } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import React from 'react';
import { useAppConfig } from '../context/AppConfigContext';
import { useAuth } from '../context/AuthContext';
import { SplashScreen } from '../screens/auth/SplashScreen';
import { CameraCaptureScreen } from '../screens/capture/CameraCaptureScreen';
import { ImagePreviewScreen } from '../screens/capture/ImagePreviewScreen';
import { ObjectConfirmationScreen } from '../screens/capture/ObjectConfirmationScreen';
import { ObjectDetectionResultsScreen } from '../screens/capture/ObjectDetectionResultsScreen';
import { HouseholdManagementScreen } from '../screens/dashboard/HouseholdManagementScreen';
import { LocationHistoryScreen } from '../screens/intelligence/LocationHistoryScreen';
import { RecommendationsScreen } from '../screens/intelligence/RecommendationsScreen';
import { StorageComparisonScreen } from '../screens/intelligence/StorageComparisonScreen';
import { ObjectDetailsScreen } from '../screens/inventory/ObjectDetailsScreen';
import { LocationSelectionScreen } from '../screens/locations/LocationSelectionScreen';
import { SettingsScreen } from '../screens/profile/SettingsScreen';
import { ImageSearchScreen } from '../screens/search/ImageSearchScreen';
import { SearchResultsScreen } from '../screens/search/SearchResultsScreen';
import { VoiceSearchScreen } from '../screens/search/VoiceSearchScreen';
import { COLORS } from '../utils/theme';
import { AuthNavigator } from './AuthNavigator';
import { MainTabNavigator } from './MainTabNavigator';
import { AppStackParamList } from './types';

const AppStack = createNativeStackNavigator<AppStackParamList>();

const NavTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    background: COLORS.background,
    card: COLORS.surface,
    primary: COLORS.primary,
    text: COLORS.textPrimary,
    border: COLORS.border,
  },
};

export const RootNavigator: React.FC = () => {
  const { isReady } = useAppConfig();
  const { user, isLoading, isAuthenticated } = useAuth();

  if (!isReady || isLoading) {
    return <SplashScreen />;
  }

  return (
    <NavigationContainer theme={NavTheme}>
      {!isAuthenticated || !user ? (
        <AuthNavigator />
      ) : (
        <AppStack.Navigator key={user.id} screenOptions={{ headerShown: false }}>
          <AppStack.Screen name="MainTabs" component={MainTabNavigator} />

          {/* Household & Hierarchical Storage Locations */}
          <AppStack.Screen
            name="HouseholdManagement"
            component={HouseholdManagementScreen}
          />
          <AppStack.Screen
            name="LocationSelection"
            component={LocationSelectionScreen}
          />

          {/* Camera, Preview, YOLO Detection & Object Confirmation */}
          <AppStack.Screen name="CameraCapture" component={CameraCaptureScreen} />
          <AppStack.Screen name="ImagePreview" component={ImagePreviewScreen} />
          <AppStack.Screen
            name="ObjectDetectionResults"
            component={ObjectDetectionResultsScreen}
          />
          <AppStack.Screen
            name="ObjectConfirmation"
            component={ObjectConfirmationScreen}
          />

          {/* Inventory Object Details */}
          <AppStack.Screen name="ObjectDetails" component={ObjectDetailsScreen} />

          {/* Multimodal Search */}
          <AppStack.Screen name="ImageSearch" component={ImageSearchScreen} />
          <AppStack.Screen name="VoiceSearch" component={VoiceSearchScreen} />
          <AppStack.Screen name="SearchResults" component={SearchResultsScreen} />

          {/* Intelligence Modules */}
          <AppStack.Screen name="LocationHistory" component={LocationHistoryScreen} />
          <AppStack.Screen
            name="StorageComparison"
            component={StorageComparisonScreen}
          />
          <AppStack.Screen name="Recommendations" component={RecommendationsScreen} />

          {/* Settings */}
          <AppStack.Screen name="Settings" component={SettingsScreen} />
        </AppStack.Navigator>
      )}
    </NavigationContainer>
  );
};
