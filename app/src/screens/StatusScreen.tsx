import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { fetchHealth, getApiUrl, type Health } from '../api/health';

const UNREACHABLE: Health = { backend: 'unreachable', postgres: 'unknown', graph: 'unknown' };

export function StatusScreen() {
  const [health, setHealth] = useState<Health | null>(null);

  const check = useCallback(async () => {
    setHealth(null); // null = loading
    try {
      setHealth(await fetchHealth());
    } catch {
      setHealth(UNREACHABLE);
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Memora</Text>
      {health ? (
        (['backend', 'postgres', 'graph'] as const).map((name) => {
          const ok = health[name] === 'ok';
          return (
            <View key={name} style={styles.row}>
              <Text style={styles.name}>{name}</Text>
              <Text style={[styles.status, { color: ok ? '#1B7F4B' : '#B3261E' }]}>
                {ok ? 'OK' : health[name]}
              </Text>
            </View>
          );
        })
      ) : (
        <ActivityIndicator size="large" />
      )}
      <Text style={styles.url}>{getApiUrl() ?? 'No API URL configured'}</Text>
      <Pressable
        accessibilityRole="button"
        style={styles.button}
        onPress={check}
        disabled={!health}
      >
        <Text style={styles.buttonText}>Check again</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: 'center', padding: 32, gap: 16, backgroundColor: '#fff' },
  title: { fontSize: 32, fontWeight: '700', marginBottom: 16 },
  row: { flexDirection: 'row', justifyContent: 'space-between' },
  name: { fontSize: 20 },
  status: { fontSize: 20, fontWeight: '700' },
  url: { fontSize: 13, color: '#666' },
  button: { backgroundColor: '#1F2A44', borderRadius: 8, padding: 16, alignItems: 'center' },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: '600' },
});
