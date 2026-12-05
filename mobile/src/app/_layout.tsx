import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import * as SplashScreen from 'expo-splash-screen';
import { Appearance, Platform } from 'react-native';

import { AnimatedSplashOverlay } from '@/components/animated-icon';

if (Platform.OS !== 'web') Appearance.setColorScheme('dark');
SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  return (
    <>
      <AnimatedSplashOverlay />
      <StatusBar style="light" />
      <Stack screenOptions={{ headerShown: false, animation: 'fade' }}>
        <Stack.Screen name="index" options={{ animation: 'none' }} />
      </Stack>
    </>
  );
}
