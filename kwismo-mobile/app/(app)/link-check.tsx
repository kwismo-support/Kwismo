import React, { useState } from 'react';
import { ActivityIndicator, ScrollView, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import * as Clipboard from 'expo-clipboard';
import { useTranslation } from 'react-i18next';
import { HeaderBar } from '@/shared/components/HeaderBar';
import { useAppTheme } from '@/shared/hooks/useAppTheme';
import { linksApi, type LinkCheckResult } from '@/features/link-protection/services/links.api';

const STYLE = {
  safe: { bg: 'bg-emerald-50 dark:bg-emerald-950/30', border: 'border-emerald-300', text: 'text-emerald-800 dark:text-emerald-300' },
  suspicious: { bg: 'bg-amber-50 dark:bg-amber-950/30', border: 'border-amber-300', text: 'text-amber-800 dark:text-amber-300' },
  dangerous: { bg: 'bg-red-50 dark:bg-red-950/30', border: 'border-red-300', text: 'text-red-800 dark:text-red-300' },
} as const;

export default function LinkCheckScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { t } = useTranslation();
  const { isDark } = useAppTheme();
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<LinkCheckResult | null>(null);
  const [failed, setFailed] = useState(false);

  const run = async () => {
    setLoading(true);
    setFailed(false);
    setResult(null);
    try {
      const r = await linksApi.check(url);
      if (r) setResult(r);
      else setFailed(true);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  const paste = async () => {
    try {
      const text = await Clipboard.getStringAsync();
      if (text) setUrl(text.trim());
    } catch {}
  };

  const reasonLabel = (code: string) => {
    const key = code.split(':')[0];
    return t(`linkGuard.reason.${key}`, { defaultValue: '' });
  };

  return (
    <View className="flex-1 bg-slate-50 dark:bg-brand-darkBg">
      <StatusBar style={isDark ? 'light' : 'dark'} />
      <HeaderBar title={t('linkGuard.checkTitle')} showBack onBack={() => router.back()} />
      <ScrollView contentContainerStyle={{ padding: 20, paddingBottom: insets.bottom + 40 }}>
        <Text className="text-xs text-slate-500 dark:text-slate-400 mb-3 leading-4">{t('linkGuard.checkDesc')}</Text>
        <TextInput
          value={url}
          onChangeText={setUrl}
          placeholder="https://…"
          placeholderTextColor="#94A3B8"
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          className="hx-12 px-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-brand-cardDark text-sm text-slate-900 dark:text-white"
        />
        <View className="flex-row gap-3 mt-3">
          <TouchableOpacity className="hx-12 flex-1 border border-brand-blue rounded-xl items-center justify-center" onPress={paste}>
            <Text className="text-brand-blue font-bold text-2xs">{t('linkGuard.paste')}</Text>
          </TouchableOpacity>
          <TouchableOpacity
            className={`hx-12 flex-1 bg-brand-blue rounded-xl items-center justify-center ${!url.trim() || loading ? 'opacity-50' : ''}`}
            onPress={run}
            disabled={!url.trim() || loading}
          >
            {loading ? <ActivityIndicator color="#FFFFFF" /> : <Text className="text-white font-bold text-2xs">{t('linkGuard.check')}</Text>}
          </TouchableOpacity>
        </View>

        {failed && <Text className="text-xs text-red-600 mt-4">{t('linkGuard.error')}</Text>}

        {result && (
          <View className={`mt-5 rounded-2xl p-5 border ${STYLE[result.level].bg} ${STYLE[result.level].border}`}>
            <Text className={`text-base font-bold mb-1 ${STYLE[result.level].text}`}>{t(`linkGuard.level.${result.level}`)}</Text>
            {!!result.domain && <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200 mb-2">{result.domain}</Text>}
            <Text className="text-xs text-slate-700 dark:text-slate-300 leading-4">{t(`linkGuard.levelDesc.${result.level}`)}</Text>
            {result.reasons.map(reasonLabel).filter(Boolean).map((label, i) => (
              <Text key={i} className="text-xs text-slate-600 dark:text-slate-400 mt-1.5">• {label}</Text>
            ))}
          </View>
        )}
      </ScrollView>
    </View>
  );
}
