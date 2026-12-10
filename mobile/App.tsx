import { StatusBar } from 'expo-status-bar';
import React from 'react';
import { MD3LightTheme, PaperProvider } from 'react-native-paper';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { AppConfigProvider } from './src/context/AppConfigContext';
import { AuthProvider } from './src/context/AuthContext';
import { HouseholdProvider } from './src/context/HouseholdContext';
import { ToastProvider } from './src/context/ToastContext';
import { RootNavigator } from './src/navigation/RootNavigator';
import { COLORS } from './src/utils/theme';

const paperTheme = {
  ...MD3LightTheme,
  colors: {
    ...MD3LightTheme.colors,
    primary: COLORS.primary,
    secondary: COLORS.accent,
    background: COLORS.background,
    surface: COLORS.surface,
    error: COLORS.danger,
  },
};

export default function App() {
  return (
    <SafeAreaProvider>
      <PaperProvider theme={paperTheme}>
        <AppConfigProvider>
          <ToastProvider>
            <AuthProvider>
              <HouseholdProvider>
                <StatusBar style="auto" />
                <RootNavigator />
              </HouseholdProvider>
            </AuthProvider>
          </ToastProvider>
        </AppConfigProvider>
      </PaperProvider>
    </SafeAreaProvider>
  );
}
