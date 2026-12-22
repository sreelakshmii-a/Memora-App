import { StatusBar } from 'expo-status-bar';

import { StatusScreen } from './src/screens/StatusScreen';

export default function App() {
  return (
    <>
      <StatusScreen />
      <StatusBar style="auto" />
    </>
  );
}
