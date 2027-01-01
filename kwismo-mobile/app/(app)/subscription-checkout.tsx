import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Modal,
  Alert,
  AppState,
  Linking,
  TextInput,
} from 'react-native';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { useTranslation } from 'react-i18next';
import { Icon } from '@/shared/ui/Icon';
import { HeaderBar } from '@/shared/components/HeaderBar';
import { useAppTheme } from '@/shared/hooks/useAppTheme';
import { useSubscriptionStore } from '@/features/subscriptions/store/subscriptionStore';
import { subscriptionsApi, type PaymentOptions } from '@/features/subscriptions/services/subscriptions.api';
import { STORE_BILLING, getStorePrice, purchasePlan, restorePurchases } from '@/features/subscriptions/services/storeBilling';
import { useAuthStore } from '@/shared/store/authStore';

const POLL_MS = 4000;
const POLL_MAX_MS = 10 * 60 * 1000;

export default function SubscriptionCheckoutScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { t, i18n } = useTranslation();
  const { isDark } = useAppTheme();
  const isEn = i18n.language?.startsWith('en');
  const params = useLocalSearchParams<{ planId: string }>();

  const { availablePlans, activatePlanLocally } = useSubscriptionStore();

  const selectedPlan = availablePlans.find((p) => p.id === params.planId) || availablePlans[0];

  const [loading, setLoading] = useState(false);
  const [options, setOptions] = useState<PaymentOptions | null>(null);
  const [country, setCountry] = useState<string | null>(null);
  const [stage, setStage] = useState<'country' | 'pay'>(STORE_BILLING ? 'pay' : 'country');
  const [storePrice, setStorePrice] = useState<string | null>(null);
  const userId = useAuthStore((s) => s.user?.id);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [search, setSearch] = useState('');
  const quote = options?.quote ?? null;
  const [waiting, setWaiting] = useState(false);
  const [checkoutUrl, setCheckoutUrl] = useState<string | null>(null);
  const [successModalVisible, setSuccessModalVisible] = useState(false);
  const paymentIdRef = useRef<string | null>(null);
  const startedAtRef = useRef(0);
  const doneRef = useRef(false);

  // Vérifie le paiement auprès du serveur (qui interroge le prestataire). Retourne true si terminé.
  const checkPayment = useCallback(async (): Promise<boolean> => {
    const id = paymentIdRef.current;
    if (!id || doneRef.current || !selectedPlan) return doneRef.current;
    const res = await subscriptionsApi.verifyPayment(id);
    if (!res) return false;
    if (res.statut === 'success') {
      doneRef.current = true;
      setWaiting(false);
      await activatePlanLocally(selectedPlan, res.dateFin);
      setSuccessModalVisible(true);
      return true;
    }
    if (res.statut === 'failed' || res.statut === 'cancelled' || res.statut === 'expired') {
      doneRef.current = true;
      setWaiting(false);
      paymentIdRef.current = null;
      Alert.alert(t('subscriptions.checkout.errorTitle'), t('subscriptions.checkout.paymentNotCompleted'));
      return true;
    }
    return false;
  }, [selectedPlan, activatePlanLocally, t]);

  // Le pays proposé par défaut vient du numéro de téléphone du compte (pas de la position du téléphone).
  useEffect(() => {
    if (!selectedPlan || STORE_BILLING) return;
    subscriptionsApi
      .getPaymentOptions(selectedPlan.id, country)
      .then((o) => {
        setOptions(o);
        if (o && !country) setCountry(o.selectedCountry);
      })
      .catch(() => setOptions(null));
  }, [selectedPlan?.id, country]);

  const flag = (code?: string | null) =>
    !code || code === 'XX'
      ? '🌍'
      : String.fromCodePoint(...code.toUpperCase().split('').map((c) => 127397 + c.charCodeAt(0)));
  const countryName = (code?: string | null) =>
    options?.countries.find((c) => c.code === code)?.name || code || t('subscriptions.checkout.chooseCountry');
  const filteredCountries = (options?.countries || []).filter((c) =>
    c.name.toLowerCase().includes(search.trim().toLowerCase()),
  );

  // Sondage tant qu'on attend la confirmation, + vérification immédiate au retour dans l'app.
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      if (Date.now() - startedAtRef.current > POLL_MAX_MS) {
        setWaiting(false);
        return;
      }
      checkPayment().catch(() => {});
    }, POLL_MS);
    const sub = AppState.addEventListener('change', (st) => {
      if (st === 'active') checkPayment().catch(() => {});
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [waiting, checkPayment]);

  if (!selectedPlan) {
    return (
      <View className="flex-1 items-center justify-center bg-slate-50 dark:bg-brand-darkBg">
        <ActivityIndicator size="large" color="#2563EB" />
      </View>
    );
  }

  useEffect(() => {
    if (STORE_BILLING && selectedPlan) getStorePrice(selectedPlan.code).then(setStorePrice).catch(() => {});
  }, [selectedPlan?.code]);

  const handleStorePay = async () => {
    if (!selectedPlan || !userId) return;
    setLoading(true);
    try {
      const r = await purchasePlan(selectedPlan.code, String(userId));
      if (r.ok) {
        await activatePlanLocally(selectedPlan, r.expiresAt ?? undefined);
        setSuccessModalVisible(true);
      } else if (!r.cancelled) {
        Alert.alert(t('subscriptions.checkout.errorTitle'), t('subscriptions.checkout.storeError'));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleRestore = async () => {
    setLoading(true);
    try {
      const ok = await restorePurchases();
      if (ok && selectedPlan) {
        const sub = await subscriptionsApi.getUserSubscription();
        await activatePlanLocally(selectedPlan, sub?.expirationDate ?? undefined);
        setSuccessModalVisible(true);
      } else {
        Alert.alert(t('subscriptions.checkout.restoreTitle'), t('subscriptions.checkout.restoreNone'));
      }
    } finally {
      setLoading(false);
    }
  };

  const handlePay = async () => {
    setLoading(true);
    try {
      const res = await subscriptionsApi.subscribe(selectedPlan.id, country);
      if (!res.success || !res.checkoutUrl || !res.paymentId) {
        Alert.alert(t('subscriptions.checkout.errorTitle'), res.message || t('subscriptions.checkout.errorDesc'));
        return;
      }
      paymentIdRef.current = res.paymentId;
      doneRef.current = false;
      startedAtRef.current = Date.now();
      setCheckoutUrl(res.checkoutUrl);
      setWaiting(true);
      await Linking.openURL(res.checkoutUrl);
    } catch (err: any) {
      Alert.alert(t('subscriptions.checkout.errorTitle'), err?.message || t('subscriptions.checkout.errorDesc'));
    } finally {
      setLoading(false);
    }
  };

  const handleSuccessClose = () => {
    setSuccessModalVisible(false);
    if (selectedPlan.max_membres > 1) {
      router.replace('/(app)/family-group' as any);
    } else {
      router.replace('/(app)/' as any);
    }
  };

  return (
    <View className="flex-1 bg-slate-50 dark:bg-brand-darkBg">
      <StatusBar style={isDark ? 'light' : 'dark'} />

      <HeaderBar
        title={t('subscriptions.checkout.title')}
        showBack
        onBack={() => router.back()}
      />

      <ScrollView
        contentContainerStyle={{ paddingBottom: insets.bottom + 40 }}
        showsVerticalScrollIndicator={false}
        className="px-5 pt-4"
      >
        {/* Carte Récapitulative de la formule */}
        <View className="rounded-3xl p-5 mb-5 border bg-white dark:bg-brand-cardDark border-slate-200 dark:border-slate-800 shadow-sm">
          <Text className="text-xs font-semibold text-brand-blue uppercase tracking-wider mb-1">
            {t('subscriptions.checkout.selectedPackage')}
          </Text>
          <Text className="text-xl font-bold font-title text-slate-900 dark:text-white">
            {isEn ? selectedPlan.nom_en : selectedPlan.nom_fr}
          </Text>

          <View className="flex-row items-center justify-between border-t border-slate-100 dark:border-slate-800 pt-4 mt-3">
            <Text className="text-xs text-slate-500 dark:text-slate-400">
              {t('subscriptions.checkout.duration')}
            </Text>
            <Text className="text-xs font-bold text-slate-900 dark:text-white">
              {selectedPlan.duree_jours} {selectedPlan.duree_jours > 1 ? t('subscriptions.daysSuffix') : t('subscriptions.daySuffix')}
            </Text>
          </View>

          <View className="flex-row items-center justify-between pt-2">
            <Text className="text-xs text-slate-500 dark:text-slate-400">
              {t('subscriptions.checkout.numbersIncluded')}
            </Text>
            <Text className="text-xs font-bold text-slate-900 dark:text-white">
              {selectedPlan.max_numeros} {selectedPlan.max_numeros > 1 ? t('subscriptions.numberPlural') : t('subscriptions.numberSingular')}
            </Text>
          </View>

          <View className="flex-row items-center justify-between pt-2">
            <Text className="text-xs text-slate-500 dark:text-slate-400">
              {t('subscriptions.checkout.membersIncluded')}
            </Text>
            <Text className="text-xs font-bold text-slate-900 dark:text-white">
              {selectedPlan.max_membres} {selectedPlan.max_membres > 1 ? t('subscriptions.memberPlural') : t('subscriptions.memberSingular')}
            </Text>
          </View>

          {quote && quote.serviceFee > 0 && (
            <View className="flex-row items-center justify-between pt-2">
              <Text className="text-xs text-slate-500 dark:text-slate-400">
                {t('subscriptions.checkout.serviceFee')}
              </Text>
              <Text className="text-xs font-bold text-slate-900 dark:text-white">
                {quote.serviceFee.toLocaleString('fr-FR')} FCFA
              </Text>
            </View>
          )}

          <View className="flex-row items-center justify-between border-t border-slate-100 dark:border-slate-800 pt-4 mt-3">
            <Text className="text-sm font-bold text-slate-900 dark:text-white">
              {t('subscriptions.checkout.totalToPay')}
            </Text>
            <Text className="text-xl font-extrabold text-brand-blue font-title">
              {STORE_BILLING && storePrice ? storePrice : `${(quote?.total ?? selectedPlan.prix_fcfa).toLocaleString('fr-FR')} FCFA`}
            </Text>
          </View>
        </View>

        {/* Pays de paiement : proposé d'après le numéro du compte, modifiable */}
        {!waiting && !STORE_BILLING && (
          <View className="p-4 rounded-2xl border mb-5 bg-white dark:bg-brand-cardDark border-slate-200 dark:border-slate-800">
            <Text className="text-[11px] font-bold uppercase tracking-wider mb-2 text-slate-500 dark:text-slate-400">
              {t('subscriptions.checkout.paymentCountry')}
            </Text>
            <TouchableOpacity
              activeOpacity={0.8}
              onPress={() => { setSearch(''); setPickerOpen(true); }}
              className="flex-row items-center hx-12"
            >
              <Text className="text-2xl mr-3">{flag(country)}</Text>
              <Text className="flex-1 text-sm font-bold text-slate-900 dark:text-white">{countryName(country)}</Text>
              <Text className="text-xs font-semibold text-brand-blue">{t('subscriptions.checkout.change')}</Text>
            </TouchableOpacity>
            {options?.defaultCountry ? (
              <Text className="text-[11px] mt-1 text-slate-500 dark:text-slate-400">
                {t('subscriptions.checkout.countryFromAccount')}
              </Text>
            ) : null}

            {stage === 'pay' && (
              <View className="mt-4">
                <Text className="text-[11px] font-bold uppercase tracking-wider mb-2 text-slate-500 dark:text-slate-400">
                  {t('subscriptions.checkout.availableMethods')}
                </Text>
                <View className="flex-row flex-wrap gap-2">
                  {(options?.methods || []).map((m) => (
                    <View key={m.code} className="px-3 py-1.5 rounded-full border border-slate-200 dark:border-slate-700">
                      <Text className="text-xs font-semibold text-slate-800 dark:text-slate-200">{m.name}</Text>
                    </View>
                  ))}
                  {(options?.methods || []).length === 0 && (
                    <Text className="text-xs text-slate-500 dark:text-slate-400">{t('subscriptions.checkout.methodsOnNextPage')}</Text>
                  )}
                </View>
                <Text className="text-[11px] mt-3 text-slate-500 dark:text-slate-400">
                  {t('subscriptions.checkout.securePayDesc')}
                </Text>
              </View>
            )}
          </View>
        )}

        {waiting ? (
          <View className="items-center mb-4">
            <ActivityIndicator size="small" color="#2563EB" />
            <Text className="text-xs text-center mt-3 text-slate-600 dark:text-slate-300">
              {t('subscriptions.checkout.waiting')}
            </Text>
            <TouchableOpacity
              onPress={() => checkoutUrl && Linking.openURL(checkoutUrl)}
              activeOpacity={0.8}
              className="mt-4 w-full hx-12 rounded-2xl border border-brand-blue items-center justify-center"
            >
              <Text className="text-sm font-bold text-brand-blue">{t('subscriptions.checkout.reopen')}</Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => checkPayment().catch(() => {})}
              activeOpacity={0.8}
              className="mt-2 w-full hx-12 rounded-2xl bg-brand-blue items-center justify-center"
            >
              <Text className="text-sm font-bold text-white">{t('subscriptions.checkout.checkNow')}</Text>
            </TouchableOpacity>
          </View>
        ) : stage === 'country' ? (
          <TouchableOpacity
            onPress={() => setStage('pay')}
            disabled={!country}
            activeOpacity={0.8}
            className="w-full hx-14 rounded-2xl bg-brand-blue items-center justify-center"
          >
            <Text className="text-sm font-bold text-white">{t('subscriptions.checkout.continue')}</Text>
          </TouchableOpacity>
        ) : STORE_BILLING ? (
          <View>
            <TouchableOpacity
              onPress={handleStorePay}
              disabled={loading || !userId}
              activeOpacity={0.8}
              className="w-full py-4 rounded-2xl bg-brand-blue items-center justify-center flex-row"
            >
              {loading ? (
                <ActivityIndicator size="small" color="#FFFFFF" />
              ) : (
                <Text className="text-sm font-bold text-white">{t('subscriptions.checkout.subscribeButton')}</Text>
              )}
            </TouchableOpacity>
            <Text className="text-[11px] mt-3 text-center text-slate-500 dark:text-slate-400">
              {t('subscriptions.checkout.storeNote')}
            </Text>
            <TouchableOpacity onPress={handleRestore} disabled={loading} className="hx-12 items-center justify-center mt-1">
              <Text className="text-xs font-semibold text-brand-blue">{t('subscriptions.checkout.restore')}</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <TouchableOpacity
            onPress={handlePay}
            disabled={loading}
            activeOpacity={0.8}
            className="w-full py-4 rounded-2xl bg-brand-blue items-center justify-center flex-row shadow-md shadow-brand-blue/30"
          >
            {loading ? (
              <ActivityIndicator size="small" color="#FFFFFF" />
            ) : (
              <>
                <Icon name="solar:lock-check-bold" size={18} color="#FFFFFF" />
                <Text className="text-sm font-bold text-white ml-2">
                  {t('subscriptions.checkout.payButton', { price: (quote?.total ?? selectedPlan.prix_fcfa).toLocaleString('fr-FR') })}
                </Text>
              </>
            )}
          </TouchableOpacity>
        )}
      </ScrollView>

      {/* Sélecteur de pays */}
      <Modal visible={pickerOpen} transparent animationType="slide" onRequestClose={() => setPickerOpen(false)}>
        <View className="flex-1 bg-black/50 justify-end">
          <View className="rounded-t-3xl bg-white dark:bg-brand-cardDark p-5" style={{ maxHeight: '80%', paddingBottom: insets.bottom + 16 }}>
            <Text className="text-base font-bold mb-3 text-slate-900 dark:text-white">{t('subscriptions.checkout.chooseCountry')}</Text>
            <TextInput
              value={search}
              onChangeText={setSearch}
              placeholder={t('subscriptions.checkout.searchCountry')}
              placeholderTextColor="#94A3B8"
              className="hx-12 px-4 rounded-xl border border-slate-200 dark:border-slate-700 text-sm text-slate-900 dark:text-white mb-3"
            />
            <ScrollView showsVerticalScrollIndicator={false}>
              {filteredCountries.map((c) => (
                <TouchableOpacity
                  key={c.code}
                  activeOpacity={0.7}
                  onPress={() => { setCountry(c.code); setStage('country'); setPickerOpen(false); }}
                  className="flex-row items-center hx-12"
                >
                  <Text className="text-2xl mr-3">{flag(c.code)}</Text>
                  <Text className={`flex-1 text-sm ${c.code === country ? 'font-bold text-brand-blue' : 'text-slate-900 dark:text-white'}`}>{c.name}</Text>
                  {c.code === country ? <Icon name="solar:check-circle-bold" size={18} color="#2563EB" /> : null}
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity onPress={() => setPickerOpen(false)} className="hx-12 items-center justify-center mt-2">
              <Text className="text-sm font-semibold text-slate-500">{t('common.close')}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Modal de Succès */}
      <Modal visible={successModalVisible} transparent animationType="fade">
        <View className="flex-1 bg-black/60 items-center justify-center p-6">
          <View className="w-full max-w-sm rounded-3xl p-6 items-center bg-white dark:bg-brand-cardDark border border-slate-100 dark:border-slate-800 shadow-2xl">
            <View className="wx-16 hx-16 rounded-full bg-emerald-500/20 items-center justify-center mb-4">
              <Icon name="solar:shield-check-bold" size={36} color="#10B981" />
            </View>

            <Text className="text-lg font-bold font-title text-center text-slate-900 dark:text-white">
              {t('subscriptions.checkout.successTitle')}
            </Text>

            <Text className="text-xs text-center mt-2 mb-6 text-slate-600 dark:text-slate-300 leading-5">
              {t('subscriptions.checkout.successMessage', {
                name: isEn ? selectedPlan.nom_en : selectedPlan.nom_fr,
                days: selectedPlan.duree_jours,
              })}
            </Text>

            <TouchableOpacity
              onPress={handleSuccessClose}
              activeOpacity={0.8}
              className="w-full py-3.5 rounded-xl bg-brand-blue items-center justify-center"
            >
              <Text className="text-xs font-bold text-white">
                {selectedPlan.max_membres > 1
                  ? t('subscriptions.checkout.goToFamily')
                  : t('subscriptions.checkout.goToDashboard')}
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}
