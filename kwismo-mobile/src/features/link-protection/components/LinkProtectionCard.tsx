import React, { useCallback, useEffect, useState } from 'react';
import { AppState, Text, TouchableOpacity, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { CustomSwitch } from '@/shared/ui/CustomSwitch';
import { callGuard } from '@/shared/services/callGuard';

/** Link protection: set Kwismo as the link opener (Android), preview the warning page, or check a link by hand. */
export function LinkProtectionCard() {
  const { t } = useTranslation();
  const router = useRouter();
  const native = callGuard.isAvailable();
  const [isDefault, setIsDefault] = useState(false);
  const [enabled, setEnabled] = useState(true);

  const refresh = useCallback(() => {
    if (!native) return;
    setIsDefault(callGuard.isDefaultBrowser());
    setEnabled(callGuard.isLinkGuardEnabled());
  }, [native]);

  useEffect(() => {
    refresh();
    const sub = AppState.addEventListener('change', (s) => s === 'active' && refresh());
    return () => sub.remove();
  }, [refresh]);

  return (
    <View className="bg-slate-50 dark:bg-slate-800 rounded-2xl p-5 mb-5 border border-slate-200 dark:border-slate-700/60">
      <Text className="text-base font-bold text-slate-900 dark:text-white mb-1.5">{t('linkGuard.title')}</Text>
      <Text className="text-xs text-slate-500 dark:text-slate-400 mb-4 leading-4">{t('linkGuard.desc')}</Text>

      {native && (
        <>
          <View className="flex-row items-center justify-between mb-3">
            <Text className="flex-1 text-xs font-semibold text-slate-700 dark:text-slate-200 pr-3">
              {isDefault ? t('linkGuard.statusOn') : t('linkGuard.statusOff')}
            </Text>
            <CustomSwitch
              value={enabled}
              onValueChange={(v: boolean) => { setEnabled(v); callGuard.setLinkGuardEnabled(v); }}
            />
          </View>
          {!isDefault && (
            <TouchableOpacity
              className="hx-12 bg-brand-blue rounded-xl px-4 flex-row justify-center items-center mb-3"
              onPress={() => callGuard.requestDefaultBrowser()}
            >
              <Text className="text-white font-bold text-2xs">{t('linkGuard.activate')}</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity
            className="hx-12 bg-red-600 rounded-xl px-4 flex-row justify-center items-center mb-3"
            onPress={() => callGuard.previewLinkWarning('dangerous')}
          >
            <Text className="text-white font-bold text-2xs">{t('linkGuard.previewDanger')}</Text>
          </TouchableOpacity>
          <TouchableOpacity
            className="hx-12 bg-brand-orange rounded-xl px-4 flex-row justify-center items-center mb-3"
            onPress={() => callGuard.previewLinkWarning('suspicious')}
          >
            <Text className="text-white font-bold text-2xs">{t('linkGuard.previewSensitive')}</Text>
          </TouchableOpacity>
        </>
      )}

      <TouchableOpacity
        className="hx-12 border border-brand-blue rounded-xl px-4 flex-row justify-center items-center"
        onPress={() => router.push('/(app)/link-check' as any)}
      >
        <Text className="text-brand-blue font-bold text-2xs">{t('linkGuard.checkManual')}</Text>
      </TouchableOpacity>
    </View>
  );
}
