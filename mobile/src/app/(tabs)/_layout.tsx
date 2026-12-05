import { NativeTabs } from 'expo-router/native-tabs';
import { AppColors } from '@/constants/app-colors';

export default function TabsLayout() {
  return (
    <NativeTabs tintColor={AppColors.accent} backgroundColor={AppColors.surface} iconColor={{ default: AppColors.muted, selected: AppColors.accent }} labelStyle={{ default: { color: AppColors.muted }, selected: { color: AppColors.accent } }} disableTransparentOnScrollEdge>
      <NativeTabs.Trigger name="home" contentStyle={{ backgroundColor: AppColors.background }}>
        <NativeTabs.Trigger.Icon sf="house.fill" md="home" />
        <NativeTabs.Trigger.Label>Home</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="timeline" contentStyle={{ backgroundColor: AppColors.background }}>
        <NativeTabs.Trigger.Icon sf="clock.arrow.trianglehead.counterclockwise.rotate.90" md="history" />
        <NativeTabs.Trigger.Label>Timeline</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="profile" contentStyle={{ backgroundColor: AppColors.background }}>
        <NativeTabs.Trigger.Icon sf="person" md="person" />
        <NativeTabs.Trigger.Label>Profile</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}
