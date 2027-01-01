import { ApiClient } from '../../../shared/services/apiClient';
import { storage } from '../../../shared/services/storage';

export interface NotificationBackendItem {
  id: string;
  texte: string;
  lu: boolean;
  date: string;
  titre?: string | null;
  categorie?: string;
  route?: string | null;
  image_url?: string | null;
  video_url?: string | null;
  lien_url?: string | null;
  lien_label?: string | null;
}

export interface PaginatedNotifications {
  items: NotificationBackendItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface NotificationPreferences {
  push_enabled: boolean;
  email_enabled: boolean;
  sms_enabled: boolean;
  alertes_securite: boolean;
  mises_a_jour: boolean;
}

const NOTIF_PREFS_KEY = 'kwismo_notif_prefs';

const defaultPrefs: NotificationPreferences = {
  push_enabled: true,
  email_enabled: true,
  sms_enabled: true,
  alertes_securite: true,
  mises_a_jour: true,
};

export const notificationsApi = {
  async getNotifications(page = 1, pageSize = 20) {
    return ApiClient.request<PaginatedNotifications>(
      `/notifications?page=${page}&page_size=${pageSize}`,
      { method: 'GET' }
    );
  },

  async getNotificationById(id: string) {
    return ApiClient.request<NotificationBackendItem>(`/notifications/${id}`, {
      method: 'GET',
    });
  },

  async deleteNotification(id: string) {
    return ApiClient.request<{ message: string }>(`/notifications/${id}`, {
      method: 'DELETE',
    });
  },

  async markAsRead(id: string) {
    return ApiClient.request<{ message: string }>(`/notifications/${id}/read`, {
      method: 'PATCH',
    });
  },

  async markAllAsRead() {
    return ApiClient.request<{ message: string }>('/notifications/read-all', {
      method: 'PATCH',
    });
  },

  async getPreferences() {
    try {
      const savedStr = await storage.getItem(NOTIF_PREFS_KEY);
      if (savedStr) {
        const parsed = JSON.parse(savedStr);
        return { success: true, data: { ...defaultPrefs, ...parsed } };
      }
    } catch {}
    return { success: true, data: defaultPrefs };
  },

  async updatePreferences(payload: Partial<NotificationPreferences>) {
    try {
      const current = await this.getPreferences();
      const updated = { ...current.data, ...payload };
      await storage.setItem(NOTIF_PREFS_KEY, JSON.stringify(updated));
      return { success: true, data: updated };
    } catch {}
    return { success: true, data: defaultPrefs };
  },

  async registerPushToken(token: string) {
    return { success: true, message: 'Push token registered locally' };
  },

  async unregisterPushToken(token: string) {
    return { success: true, message: 'Push token unregistered locally' };
  },
};
