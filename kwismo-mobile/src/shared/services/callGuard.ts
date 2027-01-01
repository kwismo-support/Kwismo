import { Platform } from 'react-native';
import Constants from 'expo-constants';
import i18next from 'i18next';
import NativeGuard from '../../../modules/kwismo-call-guard';
import { env } from '../config/env';
import { storage } from './storage';
import { activityHistoryService } from './activityHistoryService';

const REFRESH_TOKEN_KEY = 'kwismo_refresh_token';

interface NativeEvent {
  kind: 'threat' | 'incoming' | 'ended';
  phone: string;
  ts: number;
  threat?: boolean;
}

/**
 * Bridge with the native call guard (Android).
 * The native side detects calls, checks numbers and shows the overlay/notifications ALONE,
 * even when the app is closed. This file only keeps it configured and imports what it recorded.
 */
export const callGuard = {
  isAvailable(): boolean {
    return Platform.OS === 'android' && !!NativeGuard;
  },

  /** Gives the native side what it needs to work without the app: API url, tokens, language, link scheme. */
  async sync(): Promise<void> {
    if (!this.isAvailable()) return;
    try {
      const accessToken = (await storage.getItem(env.AUTH_TOKEN_KEY)) || '';
      const refreshToken = (await storage.getItem(REFRESH_TOKEN_KEY)) || '';
      const scheme = Array.isArray(Constants.expoConfig?.scheme)
        ? Constants.expoConfig?.scheme[0]
        : Constants.expoConfig?.scheme;
      NativeGuard!.configure({
        apiBase: env.API_BASE_URL,
        accessToken,
        refreshToken,
        lang: (i18next.language || 'fr').slice(0, 2),
        scheme: scheme || '',
      });
    } catch (err) {
      console.warn('[KWISMO CALL GUARD] sync failed:', err);
    }
  },

  /** Tokens refreshed natively while the app was closed must not be lost (refresh tokens rotate). */
  async adoptNativeAuth(): Promise<void> {
    if (!this.isAvailable()) return;
    try {
      const native = NativeGuard!.getNativeAuth();
      if (!native.dirty || !native.accessToken) return;
      await storage.setItem(env.AUTH_TOKEN_KEY, native.accessToken);
      if (native.refreshToken) await storage.setItem(REFRESH_TOKEN_KEY, native.refreshToken);
      const { useAuthStore } = await import('../store/authStore');
      useAuthStore.setState({
        token: native.accessToken,
        refreshToken: native.refreshToken || useAuthStore.getState().refreshToken,
      });
      NativeGuard!.ackNativeAuth();
    } catch {}
  },

  /** Imports into the in-app history what the native side saw while the app was closed. */
  async importEvents(): Promise<void> {
    if (!this.isAvailable()) return;
    try {
      const raw = NativeGuard!.drainEvents();
      const events: NativeEvent[] = JSON.parse(raw || '[]');
      for (const ev of events) {
        if (!ev.phone || ev.kind === 'ended') continue;
        const isThreat = ev.kind === 'threat';
        await activityHistoryService.addActivity({
          phone: ev.phone,
          type: isThreat ? 'common.suspectCallDetected' : 'common.incomingCall',
          category: isThreat ? 'threats' : 'verified',
          status: isThreat ? 'common.detected' : 'common.verified',
          badgeType: isThreat ? 'red' : 'green',
          timestamp: ev.ts,
        });
      }
    } catch {}
  },

  async start(): Promise<void> {
    if (!this.isAvailable()) return;
    await this.adoptNativeAuth();
    await this.sync();
    await this.importEvents();
  },

  canDrawOverlays(): boolean {
    if (!this.isAvailable()) return true;
    try {
      return NativeGuard!.canDrawOverlays();
    } catch {
      return true;
    }
  },

  openOverlaySettings(): void {
    try {
      NativeGuard?.openOverlaySettings();
    } catch {}
  },

  setEnabled(enabled: boolean): void {
    try {
      NativeGuard?.setEnabled(enabled);
    } catch {}
  },

  isEnabled(): boolean {
    try {
      return NativeGuard ? NativeGuard.isEnabled() : false;
    } catch {
      return false;
    }
  },

  // --- Protection des liens (Android) ---------------------------------------------------------------
  isDefaultBrowser(): boolean {
    try {
      return NativeGuard ? NativeGuard.isDefaultBrowser() : false;
    } catch {
      return false;
    }
  },

  requestDefaultBrowser(): void {
    try {
      NativeGuard?.requestDefaultBrowser();
    } catch {}
  },

  setLinkGuardEnabled(enabled: boolean): void {
    try {
      NativeGuard?.setLinkGuardEnabled(enabled);
    } catch {}
  },

  isLinkGuardEnabled(): boolean {
    try {
      return NativeGuard ? NativeGuard.isLinkGuardEnabled() : false;
    } catch {
      return false;
    }
  },

  previewLinkWarning(level: 'dangerous' | 'suspicious'): void {
    try {
      NativeGuard?.previewLinkWarning(level);
    } catch {}
  },

  simulate(kind: 'threat' | 'ended' | 'ended-threat', number: string): void {
    try {
      NativeGuard?.simulate(kind, number);
    } catch {}
  },
};
