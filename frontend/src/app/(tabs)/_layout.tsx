import { Tabs } from 'expo-router/js-tabs';

import { BarChartIcon, MicIcon } from '../../components/icons';
import { TabBar } from '../../components/TabBar';

export default function TabsLayout() {
  return (
    <Tabs tabBar={(props) => <TabBar {...props} />} screenOptions={{ headerShown: false }}>
      <Tabs.Screen name="index" options={{ title: 'Home', tabBarIcon: () => <MicIcon /> }} />
      <Tabs.Screen
        name="analysis"
        options={{ title: 'Analysis', tabBarIcon: () => <BarChartIcon /> }}
      />
    </Tabs>
  );
}
