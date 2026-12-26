import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'org.giftgoblin.app',
  appName: 'GiftGoblin',
  webDir: 'dist',
  server: {
    hostname: 'localhost',
    androidScheme: 'https',
    cleartext: false,
    allowNavigation: [],
  },
  android: {
    allowMixedContent: false,
    includePlugins: ['@capacitor/app', '@capacitor/browser', '@capacitor/local-notifications'],
  },
};

export default config;
