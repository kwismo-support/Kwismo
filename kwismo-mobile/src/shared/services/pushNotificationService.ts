import { Platform, Vibration } from 'react-native';
import { toast } from '@/shared/store/toastStore';
import { storage } from '@/shared/services/storage';

let Notifications: any = null;
try {
  Notifications = require('expo-notifications');
  Notifications?.setNotificationHandler?.({
    handleNotification: async () => ({
      shouldShowAlert: true,
      shouldPlaySound: true,
      shouldSetBadge: true,
      shouldShowBanner: true,
      shouldShowList: true,
    }),
  });
} catch {}

export const PushNotificationService = {
  /** Registers this device for server push (campaigns). Silent if push is not configured (no FCM key, Expo Go...). */
  async registerForServerPush() {
    if (!Notifications || Platform.OS === 'web') return;
    try {
      const Constants = require('expo-constants').default;
      const projectId = Constants?.expoConfig?.extra?.eas?.projectId || Constants?.easConfig?.projectId;
      if (!projectId) return;
      const perm = await Notifications.getPermissionsAsync();
      if (perm.status !== 'granted') return;
      const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId });
      if (!token) return;
      const { ApiClient } = require('@/shared/services/apiClient');
      await ApiClient.request('/notifications/push-token', {
        method: 'POST',
        body: { token, plateforme: Platform.OS === 'ios' ? 'ios' : 'android' },
        silent: true,
      });
    } catch (err) {
      console.warn('[KWISMO PUSH] registration skipped:', err);
    }
  },

  async requestPermissions() {
    if (!Notifications || typeof Notifications.getPermissionsAsync !== 'function') return true;
    try {
      const { status: existingStatus } = await Notifications.getPermissionsAsync();
      let finalStatus = existingStatus;
      if (existingStatus !== 'granted') {
        const { status } = await Notifications.requestPermissionsAsync();
        finalStatus = status;
      }
      if (finalStatus !== 'granted') {
        return false;
      }

      if (Platform.OS === 'android') {
        await Notifications.setNotificationChannelAsync('default', {
          name: 'Kwismo Alerts',
          importance: Notifications.AndroidImportance.MAX,
          vibrationPattern: [0, 500, 200, 500],
          lightColor: '#00A859',
        });
      }
      return true;
    } catch {
      return true;
    }
  },

  async sendLocalNotification(title: string, body: string, data?: Record<string, any>, isUrgentCallAlert: boolean = false) {
    if (!isUrgentCallAlert) {
      try {
        const prefsStr = await storage.getItem('kwismo_notif_prefs');
        if (prefsStr) {
          const parsed = JSON.parse(prefsStr);
          if (parsed.push_enabled === false) {
            return;
          }
        }
      } catch {}
    }

    try {
      Vibration.vibrate([0, 500, 200, 500]);
    } catch {}

    toast.info(body, title, 5000);

    if (Notifications && typeof Notifications.scheduleNotificationAsync === 'function') {
      try {
        await Notifications.scheduleNotificationAsync({
          content: {
            title,
            body,
            data: data || {},
            sound: 'default',
          },
          trigger: null,
        });
      } catch {}
    }
  },
};
