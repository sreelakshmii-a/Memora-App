import Constants from 'expo-constants';

export type Health = { backend: string; postgres: string; graph: string };

/**
 * Where the FastAPI server lives. In development, Metro already told the phone
 * the laptop's address (e.g. "192.168.1.5:8081"), so reuse that host with the
 * API's port instead of hardcoding an IP that changes with the Wi-Fi network.
 */
export function getApiUrl(): string | null {
  const configured = process.env.EXPO_PUBLIC_API_URL;
  if (configured) return configured.replace(/\/+$/, '');
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  return __DEV__ && host ? `http://${host}:8000` : null;
}

export async function fetchHealth(): Promise<Health> {
  const url = getApiUrl();
  if (!url) throw new Error('No API URL configured');
  // fetch has no timeout of its own; without one a wrong address hangs.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(`${url}/health`, { signal: controller.signal });
    if (!response.ok) throw new Error(`Server answered ${response.status}`);
    return (await response.json()) as Health;
  } finally {
    clearTimeout(timer);
  }
}
