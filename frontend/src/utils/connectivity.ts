import { useSyncExternalStore } from 'react';

export interface ConnectivityState {
  browserOnline: boolean;
  serverReachable: boolean;
  showingSaved: boolean;
}

let state: ConnectivityState = {
  browserOnline: typeof navigator === 'undefined' ? true : navigator.onLine,
  serverReachable: true,
  showingSaved: false,
};

const listeners = new Set<() => void>();

function update(patch: Partial<ConnectivityState>) {
  const next = { ...state, ...patch };
  if (
    next.browserOnline === state.browserOnline &&
    next.serverReachable === state.serverReachable &&
    next.showingSaved === state.showingSaved
  ) {
    return;
  }
  state = next;
  listeners.forEach((listener) => listener());
}

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => update({ browserOnline: true }));
  window.addEventListener('offline', () => update({ browserOnline: false }));
}

export function markServerUp() {
  update({ serverReachable: true, browserOnline: true, showingSaved: false });
}

export function markServerDown(showingSaved = false) {
  update({ serverReachable: false, showingSaved: showingSaved || state.showingSaved });
}

export function markShowingSaved() {
  update({ showingSaved: true });
}

export function getConnectivity(): ConnectivityState {
  return state;
}

export function isDisconnected(s: ConnectivityState = state): boolean {
  return !s.browserOnline || !s.serverReachable;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useConnectivity(): ConnectivityState {
  return useSyncExternalStore(subscribe, getConnectivity, getConnectivity);
}
