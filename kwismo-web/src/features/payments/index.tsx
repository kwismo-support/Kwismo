import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Icon } from '@iconify/react';
import { PageHeader } from '@/shared/components';
import { toast } from '@/shared/store/toastStore';
import { ConfirmDialog } from '@/shared/components/ConfirmDialog';
import { FeeRulesPanel } from './components/FeeRulesPanel';
import { paymentsApi, type PaymentRow, type PaymentSettings } from './services/payments.api';

const INPUT =
  'w-full rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-brand-blue';

const STATUS_STYLE: Record<PaymentRow['statut'], string> = {
  pending: 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
  success: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
  failed: 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300',
  cancelled: 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  expired: 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
};

export default function PaymentsPage() {
  const { t, i18n } = useTranslation(['admin', 'common']);
  const lang = i18n.language?.startsWith('en') ? 'en' : 'fr';

  const [cfg, setCfg] = useState<PaymentSettings | null>(null);
  const [rows, setRows] = useState<PaymentRow[]>([]);
  // Champs secrets : toujours vides à l'affichage (jamais pré-remplis), vidés après enregistrement.
  const [apiKey, setApiKey] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [currency, setCurrency] = useState('XAF');
  const [returnUrl, setReturnUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);

  const err = useCallback(
    (e: any) => toast.error(e?.response?.data?.detail || t('admin:payments.genericError')),
    [t],
  );

  const load = useCallback(async () => {
    try {
      const c = await paymentsApi.get();
      setCfg(c);
      setCurrency(c.currency);
      setReturnUrl(c.return_url || '');
      setRows((await paymentsApi.list()).items);
    } catch (e) {
      err(e);
    }
  }, [err]);

  useEffect(() => { load(); }, [load]);

  const save = async () => {
    setBusy(true);
    try {
      const c = await paymentsApi.save({
        api_key: apiKey.trim() || undefined,
        webhook_secret: webhookSecret.trim() || undefined,
        currency: currency.trim().toUpperCase(),
        return_url: returnUrl.trim() || null,
      });
      setCfg(c);
      setApiKey('');
      setWebhookSecret('');
      toast.success(t('admin:payments.saved'));
    } catch (e) {
      err(e);
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    try {
      const r = await paymentsApi.test();
      (r.ok ? toast.success : toast.error)(t(r.ok ? 'admin:payments.testOk' : 'admin:payments.testFail'));
    } catch (e) {
      err(e);
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    setConfirmReset(false);
    setBusy(true);
    try {
      await paymentsApi.reset();
      toast.success(t('admin:payments.resetDone'));
      await load();
    } catch (e) {
      err(e);
    } finally {
      setBusy(false);
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success(t('admin:payments.copied'));
    } catch { /* ignore */ }
  };

  const fmt = (iso: string | null) =>
    iso ? new Date(iso).toLocaleString(lang === 'en' ? 'en-GB' : 'fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—';

  return (
    <div className="space-y-6 font-body pb-12">
      <PageHeader title={t('admin:payments.pageTitle')} subtitle={t('admin:payments.pageSubtitle')} />

      <div className="bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm p-5 space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`px-2.5 py-1 rounded-full text-[11px] font-semibold ${cfg?.configured ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
            {cfg?.configured ? t('admin:payments.configured') : t('admin:payments.notConfigured')}
          </span>
          {cfg?.environment && (
            <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {t(`admin:payments.env.${cfg.environment}`)}
            </span>
          )}
        </div>

        <div className="grid md:grid-cols-2 gap-4">
          <label className="block space-y-1">
            <span className="text-xs font-semibold">{t('admin:payments.apiKey')}</span>
            <input type="password" autoComplete="new-password" value={apiKey} onChange={(e) => setApiKey(e.target.value)}
              placeholder={cfg?.api_key_masked || 'sk_live_… / sk_test_…'} className={INPUT} />
            <span className="text-[11px] text-slate-500">{t('admin:payments.apiKeyHelp')}</span>
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-semibold">{t('admin:payments.webhookSecret')}</span>
            <input type="password" autoComplete="new-password" value={webhookSecret} onChange={(e) => setWebhookSecret(e.target.value)}
              placeholder={cfg?.webhook_secret_masked || 'whsec_…'} className={INPUT} />
            <span className="text-[11px] text-slate-500">{t('admin:payments.webhookSecretHelp')}</span>
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-semibold">{t('admin:payments.currency')}</span>
            <input value={currency} maxLength={3} onChange={(e) => setCurrency(e.target.value)} className={INPUT} />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-semibold">{t('admin:payments.returnUrl')}</span>
            <input value={returnUrl} onChange={(e) => setReturnUrl(e.target.value)} placeholder="https://kwismo.com/payment/return" className={INPUT} />
          </label>
        </div>

        <div className="space-y-1">
          <span className="text-xs font-semibold">{t('admin:payments.webhookUrl')}</span>
          <div className="flex gap-2">
            <input readOnly value={cfg?.webhook_url || ''} className={`${INPUT} bg-slate-50 dark:bg-white/5`} />
            <button type="button" onClick={() => cfg && copy(cfg.webhook_url)}
              className="px-3 rounded-md border border-slate-300 dark:border-white/15 text-sm">
              <Icon icon="solar:copy-bold" />
            </button>
          </div>
          <span className="text-[11px] text-slate-500">{t('admin:payments.webhookUrlHelp')}</span>
        </div>

        <div className="flex flex-wrap gap-2 justify-end">
          <button disabled={busy || !cfg?.configured} onClick={() => setConfirmReset(true)}
            className="px-4 py-2 rounded-md text-sm border border-rose-300 text-rose-600 disabled:opacity-40">
            {t('admin:payments.reset')}
          </button>
          <button disabled={busy || !cfg?.configured} onClick={test}
            className="px-4 py-2 rounded-md text-sm border border-slate-300 dark:border-white/15 disabled:opacity-40">
            {t('admin:payments.test')}
          </button>
          <button disabled={busy} onClick={save} className="px-4 py-2 rounded-md text-sm bg-brand-blue text-white disabled:opacity-40">
            {t('admin:payments.save')}
          </button>
        </div>
      </div>

      <FeeRulesPanel />

      <div className="bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm overflow-x-auto">
        <div className="p-4 border-b border-slate-200 dark:border-white/10 text-sm font-semibold">{t('admin:payments.recent')}</div>
        {rows.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">{t('admin:payments.empty')}</div>
        ) : (
          <table className="w-full text-xs">
            <thead className="text-left text-slate-500">
              <tr>
                <th className="p-3">{t('admin:payments.colDate')}</th>
                <th className="p-3">{t('admin:payments.colPlan')}</th>
                <th className="p-3">{t('admin:payments.colAmount')}</th>
                <th className="p-3">{t('admin:payments.colFee')}</th>
                <th className="p-3">{t('admin:payments.colEnv')}</th>
                <th className="p-3">{t('admin:payments.colStatus')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-slate-100 dark:border-white/5">
                  <td className="p-3">{fmt(r.date_creation)}</td>
                  <td className="p-3">{r.plan_code}</td>
                  <td className="p-3">{r.montant.toLocaleString()} {r.devise}</td>
                  <td className="p-3">{r.frais ? `${r.frais.toLocaleString()} (${r.frais_payeur === 'user' ? t('admin:payments.fees.payer.user') : t('admin:payments.fees.payer.company')})` : '—'}</td>
                  <td className="p-3">{r.environnement || '—'}</td>
                  <td className="p-3">
                    <span className={`px-2 py-0.5 rounded-full font-semibold ${STATUS_STYLE[r.statut]}`}>{t(`admin:payments.status.${r.statut}`)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <ConfirmDialog
        isOpen={confirmReset}
        title={t('admin:payments.resetTitle')}
        description={t('admin:payments.resetMsg')}
        onConfirm={reset}
        onClose={() => setConfirmReset(false)}
      />
    </div>
  );
}
