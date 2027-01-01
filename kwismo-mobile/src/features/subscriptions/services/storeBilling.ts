/**
 * Achats integres (App Store / Google Play) pour les abonnements.
 *
 * Actif uniquement dans les builds des boutiques (profil EAS « production » : EXPO_PUBLIC_STORE_BILLING=1).
 * Les APK telecharges hors boutique (prod-apk, staging, dev) gardent le paiement par page web.
 * Le telephone n'active jamais rien seul : le justificatif est verifie par le serveur aupres du store.
 */
import { Platform } from 'react-native';
import Constants from 'expo-constants';
import { apiClient } from '@/shared/services/apiClient';

export const STORE_BILLING =
  process.env.EXPO_PUBLIC_STORE_BILLING === '1' &&
  (Platform.OS === 'ios' || Platform.OS === 'android') &&
  Constants.appOwnership !== 'expo';

export function productIdFor(planCode: string): string {
  return 'kwismo_' + planCode.toLowerCase().replace(/-/g, '_');
}

export type StorePurchaseResult =
  | { ok: true; expiresAt: string | null }
  | { ok: false; cancelled: boolean; message?: string };

function iap(): any | null {
  try {
    return require('expo-iap');
  } catch {
    return null;
  }
}

async function verifyOnServer(purchase: any, productId: string): Promise<string | null> {
  const token: string | null | undefined = purchase?.purchaseToken;
  if (!token) throw new Error('missing token');
  const res = await apiClient.post('/subscriptions/store/verify', {
    platform: Platform.OS === 'ios' ? 'ios' : 'android',
    product_id: productId,
    purchase_token: token,
    package_name: purchase?.packageNameAndroid || undefined,
  });
  if (!res.success) throw new Error(res.message || 'verification failed');
  return res.data?.expires_at ?? null;
}

/** Prix localise affiche par le store (ex. « 2 500 FCFA »), ou null si indisponible. */
export async function getStorePrice(planCode: string): Promise<string | null> {
  const m = iap();
  if (!STORE_BILLING || !m) return null;
  try {
    await m.initConnection();
    const list = await m.fetchProducts({ skus: [productIdFor(planCode)], type: 'subs' });
    return list?.[0]?.displayPrice ?? null;
  } catch {
    return null;
  }
}

export async function purchasePlan(planCode: string, userId: string): Promise<StorePurchaseResult> {
  const m = iap();
  if (!STORE_BILLING || !m) return { ok: false, cancelled: false, message: 'unavailable' };
  const productId = productIdFor(planCode);
  try {
    await m.initConnection();
    const list = await m.fetchProducts({ skus: [productId], type: 'subs' });
    const product = list?.[0];
    if (!product) return { ok: false, cancelled: false, message: 'product_not_found' };
    const offerToken: string | undefined = product.subscriptionOffers?.[0]?.offerToken;

    return await new Promise<StorePurchaseResult>((resolve) => {
      let settled = false;
      const done = (r: StorePurchaseResult) => {
        if (settled) return;
        settled = true;
        okSub?.remove?.();
        errSub?.remove?.();
        resolve(r);
      };
      const okSub = m.purchaseUpdatedListener(async (purchase: any) => {
        if (purchase?.productId !== productId) return;
        try {
          const expiresAt = await verifyOnServer(purchase, productId);
          await m.finishTransaction({ purchase, isConsumable: false });
          done({ ok: true, expiresAt });
        } catch (e: any) {
          // Non termine : le store rejouera l'achat, aucun debit perdu.
          done({ ok: false, cancelled: false, message: e?.message || 'verify_failed' });
        }
      });
      const errSub = m.purchaseErrorListener((err: any) => {
        done({ ok: false, cancelled: err?.code === 'user-cancelled', message: err?.message });
      });
      m.requestPurchase({
        type: 'subs',
        request: {
          apple: { sku: productId },
          google: {
            skus: [productId],
            obfuscatedAccountId: userId,
            subscriptionOffers: offerToken ? [{ sku: productId, offerToken }] : undefined,
          },
        },
      }).catch((e: any) => done({ ok: false, cancelled: e?.code === 'user-cancelled', message: e?.message }));
    });
  } catch (e: any) {
    return { ok: false, cancelled: false, message: e?.message };
  }
}

/** « Restaurer mes achats » (exige par Apple) : re-verifie les abonnements actifs du compte store. */
export async function restorePurchases(): Promise<boolean> {
  const m = iap();
  if (!STORE_BILLING || !m) return false;
  try {
    await m.initConnection();
    if (Platform.OS === 'ios') await m.restorePurchases?.();
    const owned: any[] = (await m.getAvailablePurchases()) || [];
    let restored = false;
    for (const p of owned) {
      if (typeof p?.productId === 'string' && p.productId.startsWith('kwismo_')) {
        try {
          await verifyOnServer(p, p.productId);
          restored = true;
        } catch {
          /* expire ou autre compte : ignore */
        }
      }
    }
    return restored;
  } catch {
    return false;
  }
}
