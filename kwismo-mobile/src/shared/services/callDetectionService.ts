import { Platform } from 'react-native';
import { callGuard } from '@/shared/services/callGuard';

/**
 * Entry point kept for the app layout. Real call detection is native (modules/kwismo-call-guard):
 * it is registered in the Android manifest, so it runs when the app is closed, cleared from
 * recents or after a reboot. The JS side only configures it and imports what it recorded.
 */
class CallDetectionService {
  private started = false;

  async init(): Promise<void> {
    if (Platform.OS !== 'android') return;
    if (!this.started) {
      this.started = true;
    }
    await callGuard.start();
  }

  /** Called whenever the app comes back to the foreground. */
  async refresh(): Promise<void> {
    if (Platform.OS !== 'android') return;
    await callGuard.start();
  }
}

export const callDetectionService = new CallDetectionService();
