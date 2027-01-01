import { requireOptionalNativeModule } from 'expo';

export interface NativeAuth {
  dirty: boolean;
  accessToken: string;
  refreshToken: string;
}

export interface KwismoCallGuardNative {
  configure(options: {
    apiBase?: string;
    accessToken?: string;
    refreshToken?: string;
    lang?: string;
    scheme?: string;
    enabled?: boolean;
  }): void;
  getNativeAuth(): NativeAuth;
  ackNativeAuth(): void;
  drainEvents(): string;
  setEnabled(enabled: boolean): void;
  isEnabled(): boolean;
  canDrawOverlays(): boolean;
  openOverlaySettings(): void;
  isDefaultBrowser(): boolean;
  requestDefaultBrowser(): void;
  setLinkGuardEnabled(enabled: boolean): void;
  isLinkGuardEnabled(): boolean;
  previewLinkWarning(level: 'dangerous' | 'suspicious'): void;
  simulate(kind: 'threat' | 'ended' | 'ended-threat', number: string): void;
}

/** null on iOS / Expo Go / web: the module only exists in Android native builds. */
export default requireOptionalNativeModule<KwismoCallGuardNative>('KwismoCallGuard');
