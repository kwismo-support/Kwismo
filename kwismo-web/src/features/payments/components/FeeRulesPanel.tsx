import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from '@/shared/store/toastStore';
import { paymentsApi, type FeeRule } from '../services/payments.api';

const INPUT =
  'rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-2 py-1.5 text-xs outline-none focus:ring-1 focus:ring-brand-blue';

const EMPTY: FeeRule = { label: '', enabled: true, countries: [], payer: 'user', kind: 'percent', value: 0, min_fee: null, max_fee: null };

export function FeeRulesPanel() {
  const { t } = useTranslation('admin');
  const [rules, setRules] = useState<FeeRule[]>([]);
  const [groups, setGroups] = useState<Record<string, string[]>>({});
  const [busy, setBusy] = useState(false);
  const [simAmount, setSimAmount] = useState('5000');
  const [simCountry, setSimCountry] = useState('');
  const [simOut, setSimOut] = useState<string>('');

  const err = useCallback((e: any) => {
    const d = e?.response?.data?.detail;
    toast.error(typeof d === 'string' ? d : t('payments.genericError'));
  }, [t]);

  useEffect(() => {
    paymentsApi.getFees().then((r) => { setRules(r.rules); setGroups(r.groups); }).catch(err);
  }, [err]);

  const patch = (i: number, p: Partial<FeeRule>) => setRules((rs) => rs.map((r, k) => (k === i ? { ...r, ...p } : r)));
  const move = (i: number, d: number) => setRules((rs) => {
    const j = i + d;
    if (j < 0 || j >= rs.length) return rs;
    const c = [...rs];
    [c[i], c[j]] = [c[j], c[i]];
    return c;
  });
  const parseCountries = (v: string) => v.split(/[\s,;]+/).map((c) => c.trim().toUpperCase()).filter(Boolean);
  const num = (v: string) => (v.trim() === '' ? null : Math.max(0, Math.floor(Number(v) || 0)));

  const save = async () => {
    setBusy(true);
    try {
      const r = await paymentsApi.saveFees(rules);
      setRules(r.rules);
      toast.success(t('payments.fees.saved'));
    } catch (e) { err(e); } finally { setBusy(false); }
  };

  const simulate = async () => {
    try {
      const r = await paymentsApi.previewFee(Number(simAmount) || 0, simCountry.trim() || undefined);
      setSimOut(t('payments.fees.simResult', { fee: r.fee, total: r.total, payer: t(`payments.fees.payer.${r.payer}`) }));
    } catch (e) { err(e); }
  };

  return (
    <div className="bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm p-5 space-y-4">
      <div>
        <h2 className="text-sm font-semibold">{t('payments.fees.title')}</h2>
        <p className="text-[11px] text-slate-500">{t('payments.fees.help')}</p>
      </div>

      {rules.length === 0 && <p className="text-xs text-slate-500">{t('payments.fees.none')}</p>}

      {rules.map((r, i) => (
        <div key={r.id || i} className="rounded-lg border border-slate-200 dark:border-white/10 p-3 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <input className={`${INPUT} w-44`} placeholder={t('payments.fees.label')} value={r.label} onChange={(e) => patch(i, { label: e.target.value })} />
            <label className="text-xs flex items-center gap-1">
              <input type="checkbox" checked={r.enabled} onChange={(e) => patch(i, { enabled: e.target.checked })} /> {t('payments.fees.enabled')}
            </label>
            <div className="ml-auto flex gap-1">
              <button type="button" className={INPUT} onClick={() => move(i, -1)}>↑</button>
              <button type="button" className={INPUT} onClick={() => move(i, 1)}>↓</button>
              <button type="button" className={`${INPUT} text-rose-600`} onClick={() => setRules((rs) => rs.filter((_, k) => k !== i))}>✕</button>
            </div>
          </div>
          <div className="grid md:grid-cols-3 gap-2 text-xs">
            <label className="space-y-1">
              <span className="font-semibold">{t('payments.fees.payerLabel')}</span>
              <select className={`${INPUT} w-full`} value={r.payer} onChange={(e) => patch(i, { payer: e.target.value as FeeRule['payer'] })}>
                <option value="user">{t('payments.fees.payer.user')}</option>
                <option value="company">{t('payments.fees.payer.company')}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold">{t('payments.fees.kindLabel')}</span>
              <select className={`${INPUT} w-full`} value={r.kind} onChange={(e) => patch(i, { kind: e.target.value as FeeRule['kind'] })}>
                <option value="percent">{t('payments.fees.kind.percent')}</option>
                <option value="fixed">{t('payments.fees.kind.fixed')}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold">{r.kind === 'percent' ? t('payments.fees.valuePercent') : t('payments.fees.valueFixed')}</span>
              <input type="number" min={0} step="any" className={`${INPUT} w-full`} value={r.value} onChange={(e) => patch(i, { value: Number(e.target.value) })} />
            </label>
            <label className="space-y-1">
              <span className="font-semibold">{t('payments.fees.min')}</span>
              <input type="number" min={0} className={`${INPUT} w-full`} value={r.min_fee ?? ''} onChange={(e) => patch(i, { min_fee: num(e.target.value) })} />
            </label>
            <label className="space-y-1">
              <span className="font-semibold">{t('payments.fees.max')}</span>
              <input type="number" min={0} className={`${INPUT} w-full`} value={r.max_fee ?? ''} onChange={(e) => patch(i, { max_fee: num(e.target.value) })} />
            </label>
            <label className="space-y-1">
              <span className="font-semibold">{t('payments.fees.countries')}</span>
              <input className={`${INPUT} w-full`} placeholder="CM, GA, SN" value={r.countries.join(', ')}
                onChange={(e) => patch(i, { countries: parseCountries(e.target.value) })} />
            </label>
          </div>
          <div className="flex flex-wrap gap-1.5 items-center text-[11px] text-slate-500">
            <span>{r.countries.length === 0 ? t('payments.fees.allCountries') : t('payments.fees.onlyCountries')}</span>
            {Object.entries(groups).map(([g, list]) => (
              <button key={g} type="button" className={INPUT} onClick={() => patch(i, { countries: Array.from(new Set([...r.countries, ...list])) })}>+ {g}</button>
            ))}
            <button type="button" className={INPUT} onClick={() => patch(i, { countries: [] })}>{t('payments.fees.everywhere')}</button>
          </div>
        </div>
      ))}

      <div className="flex flex-wrap gap-2 justify-between items-center">
        <button type="button" className="px-3 py-1.5 rounded-md text-xs border border-slate-300 dark:border-white/15" onClick={() => setRules((rs) => [...rs, { ...EMPTY }])}>
          + {t('payments.fees.add')}
        </button>
        <button type="button" disabled={busy} onClick={save} className="px-4 py-2 rounded-md text-sm bg-brand-blue text-white disabled:opacity-40">
          {t('payments.fees.save')}
        </button>
      </div>

      <div className="border-t border-slate-200 dark:border-white/10 pt-3 flex flex-wrap items-end gap-2 text-xs">
        <label className="space-y-1"><span className="font-semibold">{t('payments.fees.simAmount')}</span>
          <input type="number" className={`${INPUT} w-28 block`} value={simAmount} onChange={(e) => setSimAmount(e.target.value)} /></label>
        <label className="space-y-1"><span className="font-semibold">{t('payments.fees.simCountry')}</span>
          <input maxLength={2} className={`${INPUT} w-16 block`} value={simCountry} onChange={(e) => setSimCountry(e.target.value)} /></label>
        <button type="button" className={INPUT} onClick={simulate}>{t('payments.fees.simulate')}</button>
        {simOut && <span className="font-semibold">{simOut}</span>}
      </div>
      <p className="text-[11px] text-slate-500">{t('payments.fees.accountNote')}</p>
    </div>
  );
}
