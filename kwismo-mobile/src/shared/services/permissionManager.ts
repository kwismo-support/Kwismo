import { Platform, PermissionsAndroid } from 'react-native';
import Constants from 'expo-constants';
import * as Contacts from 'expo-contacts/legacy';
import { callGuard } from './callGuard';

export interface PermissionStatusResult {
  hasAll: boolean;
  contacts: boolean;
  notifications: boolean;
  callLog: boolean;
  overlay: boolean;
  missingPermissions: string[];
}

/** Flip to true when the SMS model is trained and the disclosure screen exists. */
export const SMS_PROTECTION_ENABLED = false;

let Notifications: any = null;
try {
  Notifications = require('expo-notifications');
} catch {}

const isExpoGo =
  Constants.appOwnership === 'expo' ||
  (Constants as any).executionEnvironment === 'storeClient';

export const permissionManager = {
  async checkPermissions(): Promise<PermissionStatusResult> {
    let contactsGranted = false;
    let notificationsGranted = false;
    let callLogGranted = false;
    const missingPermissions: string[] = [];

    try {
      if (Platform.OS === 'android') {
        const nativeContacts = await PermissionsAndroid.check(
          PermissionsAndroid.PERMISSIONS.READ_CONTACTS
        );
        const contactsRes = await Contacts.getPermissionsAsync();
        contactsGranted = nativeContacts || contactsRes.status === 'granted' || contactsRes.granted === true;
      } else {
        const contactsRes = await Contacts.getPermissionsAsync();
        contactsGranted = contactsRes.status === 'granted' || contactsRes.granted === true;
      }
    } catch {
      contactsGranted = false;
    }
    if (!contactsGranted) missingPermissions.push('contacts');

    try {
      if (Notifications && typeof Notifications.getPermissionsAsync === 'function') {
        const notifRes = await Notifications.getPermissionsAsync();
        notificationsGranted = notifRes.status === 'granted' || notifRes.granted === true;
      } else {
        notificationsGranted = true;
      }
      if (Platform.OS === 'android' && Platform.Version >= 33) {
        const nativeNotif = await PermissionsAndroid.check(
          PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS
        );
        if (nativeNotif) notificationsGranted = true;
      }
    } catch {
      notificationsGranted = true;
    }
    if (!notificationsGranted) missingPermissions.push('notifications');

    if (Platform.OS === 'android') {
      try {
        if (isExpoGo) {
          callLogGranted = true;
        } else {
          const hasReadCallLog = await PermissionsAndroid.check(
            PermissionsAndroid.PERMISSIONS.READ_CALL_LOG
          );
          const hasReadPhoneState = await PermissionsAndroid.check(
            PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE
          );
          callLogGranted = hasReadCallLog || hasReadPhoneState;
        }
      } catch {
        callLogGranted = true;
      }
    } else {
      callLogGranted = true;
    }
    if (!callLogGranted) missingPermissions.push('callLog');

    // Display over other apps: required for the warning/post-call card shown while the app is closed.
    const overlayGranted = Platform.OS !== 'android' || isExpoGo || callGuard.canDrawOverlays();
    if (!overlayGranted) missingPermissions.push('overlay');

    const hasAll = contactsGranted && notificationsGranted && callLogGranted && overlayGranted;

    return {
      hasAll,
      contacts: contactsGranted,
      notifications: notificationsGranted,
      callLog: callLogGranted,
      overlay: overlayGranted,
      missingPermissions,
    };
  },

  async requestAllPermissions(): Promise<PermissionStatusResult> {
    try {
      if (Platform.OS === 'android') {
        try {
          await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.READ_CONTACTS);
        } catch {}
      }
      await Contacts.requestPermissionsAsync();
    } catch {}

    try {
      if (Notifications && typeof Notifications.requestPermissionsAsync === 'function') {
        await Notifications.requestPermissionsAsync();
      }
    } catch {}

    if (Platform.OS === 'android' && !isExpoGo) {
      try {
        const perms: any[] = [
          PermissionsAndroid.PERMISSIONS.READ_CALL_LOG,
          PermissionsAndroid.PERMISSIONS.WRITE_CALL_LOG,
          PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE,
          PermissionsAndroid.PERMISSIONS.CALL_PHONE,
          PermissionsAndroid.PERMISSIONS.READ_CONTACTS,
          PermissionsAndroid.PERMISSIONS.WRITE_CONTACTS,
        ];
        // SMS protection: permissions stay declared in app.json, but the runtime
        // prompt is only shown once the feature ships (prominent disclosure first).
        if (SMS_PROTECTION_ENABLED) {
          perms.push(
            PermissionsAndroid.PERMISSIONS.READ_SMS,
            PermissionsAndroid.PERMISSIONS.RECEIVE_SMS,
          );
        }
        if (Platform.Version >= 33) {
          perms.push(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
        }
        await PermissionsAndroid.requestMultiple(perms);
      } catch {}
    }

    if (Platform.OS === 'android' && !isExpoGo && !callGuard.canDrawOverlays()) {
      callGuard.openOverlaySettings();
    }

    return this.checkPermissions();
  },
};

