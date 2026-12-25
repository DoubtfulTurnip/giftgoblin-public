import { Capacitor, PluginListenerHandle } from '@capacitor/core';
import { LocalNotifications } from '@capacitor/local-notifications';
import { PushNotifications } from '@capacitor/push-notifications';
import api from '../services/api';
import { safeInAppPath } from './nativeAuth';

const TOKEN_KEY = 'push_token';
const REGISTRATION_TIMEOUT_MS = 15000;
const CHANNEL_ID = 'giftgoblin';

export interface PhoneStatus {
  ok: boolean;
  detail: string;
}

let listening = false;
let nextNotificationId = Math.floor(Date.now() / 1000) % 2000000000;
let handles: PluginListenerHandle[] = [];
let lastStatus: PhoneStatus | null = null;
let waiter: { resolve: (status: PhoneStatus) => void } | null = null;
let inFlight: Promise<PhoneStatus> | null = null;

async function ensureChannel() {
  if (Capacitor.getPlatform() !== 'android') return;
  try {
    await PushNotifications.createChannel({
      id: CHANNEL_ID,
      name: 'GiftGoblin',
      description: 'Notifications from GiftGoblin',
      importance: 4,
      visibility: 1,
      vibration: true,
    });
  } catch {}
}

export const getPhoneStatus = (): PhoneStatus | null => lastStatus;

function finish(status: PhoneStatus) {
  lastStatus = status;
  waiter?.resolve(status);
  waiter = null;
}

async function ensureListeners() {
  if (listening) return;
  listening = true;
  handles.push(await PushNotifications.addListener('registration', async ({ value }) => {
    localStorage.setItem(TOKEN_KEY, value);
    try {
      await api.registerDevice(value);
      finish({ ok: true, detail: 'This phone is registered for push notifications.' });
    } catch (err: any) {
      const reason = err.response?.data?.detail || (err.response?.status ? `HTTP ${err.response.status}` : 'no response from the server');
      finish({ ok: false, detail: `The server did not accept this phone: ${reason}` });
    }
  }));
  handles.push(await PushNotifications.addListener('registrationError', ({ error }) => {
    finish({ ok: false, detail: `Firebase could not register this phone: ${error}` });
  }));
}

async function runRegistration(): Promise<PhoneStatus> {
  if (!Capacitor.isNativePlatform()) {
    return { ok: false, detail: 'Push notifications for phones only work in the Android app.' };
  }
  try {
    await ensureListeners();
    await ensureChannel();
    let permission = await PushNotifications.checkPermissions();
    if (permission.receive === 'prompt' || permission.receive === 'prompt-with-rationale') {
      permission = await PushNotifications.requestPermissions();
    }
    if (permission.receive !== 'granted') {
      lastStatus = { ok: false, detail: "Notifications are turned off for GiftGoblin. Allow them in your phone's app settings." };
      return lastStatus;
    }
    const result = new Promise<PhoneStatus>((resolve) => {
      const current = { resolve };
      waiter = current;
      setTimeout(() => {
        if (waiter === current) {
          finish({ ok: false, detail: 'Firebase did not answer within 15 seconds. Check the phone is online and has Google Play services.' });
        }
      }, REGISTRATION_TIMEOUT_MS);
    });
    await PushNotifications.register();
    return await result;
  } catch (err: any) {
    handles.forEach((handle) => handle.remove().catch(() => {}));
    handles = [];
    listening = false;
    lastStatus = { ok: false, detail: `Could not start push notifications: ${err?.message || err}` };
    return lastStatus;
  }
}

export function listenForForegroundPush(): () => void {
  if (!Capacitor.isNativePlatform()) return () => {};
  const handle = PushNotifications.addListener('pushNotificationReceived', async (notification) => {
    try {
      await LocalNotifications.schedule({
        notifications: [
          {
            id: nextNotificationId++,
            title: notification.title || 'GiftGoblin',
            body: notification.body || '',
            channelId: CHANNEL_ID,
            isExactNotification: false,
            extra: { link: notification.data?.link },
          },
        ],
      });
    } catch {}
  });
  return () => {
    handle.then((h) => h.remove()).catch(() => {});
  };
}

export function listenForNotificationTaps(onOpen: (path: string) => void): () => void {
  if (!Capacitor.isNativePlatform()) return () => {};
  const open = (link: unknown) => {
    const path = safeInAppPath(link);
    if (path) onOpen(path);
  };
  const remote = PushNotifications.addListener('pushNotificationActionPerformed', (action) => {
    open(action.notification?.data?.link);
  });
  const local = LocalNotifications.addListener('localNotificationActionPerformed', (action) => {
    open(action.notification?.extra?.link);
  });
  return () => {
    remote.then((h) => h.remove()).catch(() => {});
    local.then((h) => h.remove()).catch(() => {});
  };
}

export function registerPhone(): Promise<PhoneStatus> {
  if (!inFlight) {
    inFlight = runRegistration().finally(() => {
      inFlight = null;
    });
  }
  return inFlight;
}

export async function startPushNotifications(): Promise<void> {
  await registerPhone();
}

export async function forgetPushDevice(): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) return;
  try {
    await api.unregisterDevice(token);
  } catch {}
  localStorage.removeItem(TOKEN_KEY);
}
