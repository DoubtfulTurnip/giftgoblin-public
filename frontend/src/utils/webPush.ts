import api from '../services/api';
import { isNativeApp } from './nativeAuth';

const PREF_KEY = 'web_push_enabled';

export type WebPushState = 'unsupported' | 'denied' | 'off' | 'on';

export function isWebPushSupported(): boolean {
  return (
    !isNativeApp() &&
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  );
}

function urlBase64ToUint8Array(value: string): Uint8Array<ArrayBuffer> {
  const padded = value + '='.repeat((4 - (value.length % 4)) % 4);
  const raw = atob(padded.replace(/-/g, '+').replace(/_/g, '/'));
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

async function currentSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration('/sw.js');
  return registration ? registration.pushManager.getSubscription() : null;
}

function toPayload(subscription: PushSubscription) {
  const json = subscription.toJSON();
  return {
    endpoint: subscription.endpoint,
    keys: { p256dh: json.keys?.p256dh || '', auth: json.keys?.auth || '' },
  };
}

export async function getCurrentWebPushEndpoint(): Promise<string | undefined> {
  try {
    return (await currentSubscription())?.endpoint;
  } catch {
    return undefined;
  }
}

export async function getWebPushState(): Promise<WebPushState> {
  if (!isWebPushSupported()) return 'unsupported';
  if (Notification.permission === 'denied') return 'denied';
  if (localStorage.getItem(PREF_KEY) !== '1' || Notification.permission !== 'granted') return 'off';
  try {
    return (await currentSubscription()) ? 'on' : 'off';
  } catch {
    return 'off';
  }
}

export async function enableWebPush(): Promise<WebPushState> {
  if (!isWebPushSupported()) return 'unsupported';
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') return permission === 'denied' ? 'denied' : 'off';

  await navigator.serviceWorker.register('/sw.js');
  const registration = await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  if (existing) await existing.unsubscribe();

  const key = await api.getWebPushKey();
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(key),
  });
  await api.registerWebPush(toPayload(subscription));
  localStorage.setItem(PREF_KEY, '1');
  return 'on';
}

export async function disableWebPush(): Promise<void> {
  localStorage.removeItem(PREF_KEY);
  if (!isWebPushSupported()) return;
  try {
    const subscription = await currentSubscription();
    if (!subscription) return;
    const endpoint = subscription.endpoint;
    await subscription.unsubscribe();
    await api.unregisterWebPush(endpoint).catch(() => {});
  } catch {}
}

export async function syncWebPush(): Promise<void> {
  if (!isWebPushSupported() || localStorage.getItem(PREF_KEY) !== '1') return;
  if (Notification.permission !== 'granted') return;
  try {
    const subscription = await currentSubscription();
    if (subscription) await api.registerWebPush(toPayload(subscription));
  } catch {}
}
