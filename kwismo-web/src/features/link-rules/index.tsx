import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { PageHeader } from '@/shared/components';
import { toast } from '@/shared/store/toastStore';
import { ConfirmDialog } from '@/shared/components/ConfirmDialog';
import { linkRulesApi, type LinkCheckResult, type LinkRule } from './services/linkRules.api';

const INPUT =
  'w-full rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-brand-blue';
const CARD = 'bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm p-5 space-y-4';
const PAGE_SIZE = 20;

const LEVEL_STYLE: Record<LinkCheckResult['level'], string> = {
  safe: 'bg-emerald-100 text-emerald-700',
  suspicious: 'bg-amber-100 text-amber-700',
  dangerous: 'bg-rose-100 text-rose-700',
};

export default function LinkRulesPage() {
  const { t, i18n } = useTranslation(['admin']);
  const lang = i18n.language?.startsWith('en') ? 'en' : 'fr';

  const [rows, setRows] = useState<LinkRule[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [domain, setDomain] = useState('');
  const [type, setType] = useState<'block' | 'allow'>('block');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [toDelete, setToDelete] = useState<LinkRule | null>(null);
  const [testUrl, setTestUrl] = useState('');
  const [result, setResult] = useState<LinkCheckResult | null>(null);

  const err = useCallback(
    (e: any) => toast.error(e?.response?.data?.detail?.toString?.() || t('admin:linkRules.genericError')),
    [t],
  );

  const load = useCallback(async () => {
    try {
      const r = await linkRulesApi.list({ page, page_size: PAGE_SIZE, q: q.trim() || undefined, type: typeFilter || undefined });
      setRows(r.items);
      setTotal(r.total);
    } catch (e) {
      err(e);
    }
  }, [page, q, typeFilter, err]);

  useEffect(() => { load(); }, [load]);

  const add = async () => {
    if (domain.trim().length < 3) return;
    setBusy(true);
    try {
      await linkRulesApi.add({ domain: domain.trim(), type, note: note.trim() || null });
      setDomain('');
      setNote('');
      toast.success(t('admin:linkRules.added'));
      setPage(1);
      await load();
    } catch (e) {
      err(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!toDelete) return;
    const id = toDelete.id;
    setToDelete(null);
    try {
      await linkRulesApi.remove(id);
      toast.success(t('admin:linkRules.deleted'));
      await load();
    } catch (e) {
      err(e);
    }
  };

  const sync = async () => {
    setBusy(true);
    try {
      const r = await linkRulesApi.syncFeeds();
      toast.success(t('admin:linkRules.synced', { added: r.added, skipped: r.skipped }));
      await load();
    } catch (e) {
      err(e);
    } finally {
      setBusy(false);
    }
  };

  const check = async () => {
    if (testUrl.trim().length < 4) return;
    try {
      setResult(await linkRulesApi.check(testUrl.trim()));
    } catch (e) {
      err(e);
    }
  };

  const fmt = (iso: string) =>
    new Date(iso).toLocaleString(lang === 'en' ? 'en-GB' : 'fr-FR', { dateStyle: 'short', timeStyle: 'short' });
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-6 font-body pb-12">
      <PageHeader title={t('admin:linkRules.pageTitle')} subtitle={t('admin:linkRules.pageSubtitle')} />

      <div className={CARD}>
        <h3 className="text-sm font-bold">{t('admin:linkRules.addTitle')}</h3>
        <div className="grid md:grid-cols-4 gap-3">
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="orange-money-gain.top" className={INPUT} />
          <select value={type} onChange={(e) => setType(e.target.value as 'block' | 'allow')} className={INPUT}>
            <option value="block">{t('admin:linkRules.block')}</option>
            <option value="allow">{t('admin:linkRules.allow')}</option>
          </select>
          <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} placeholder={t('admin:linkRules.note')} className={INPUT} />
          <button onClick={add} disabled={busy || domain.trim().length < 3}
            className="rounded-md bg-brand-blue text-white text-sm font-semibold px-4 py-2 disabled:opacity-50">
            {t('admin:linkRules.add')}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button onClick={sync} disabled={busy}
            className="rounded-md border border-slate-300 dark:border-white/15 text-sm font-semibold px-4 py-2 disabled:opacity-50">
            {t('admin:linkRules.sync')}
          </button>
          <span className="text-[11px] text-slate-500">{t('admin:linkRules.syncHelp')}</span>
        </div>
      </div>

      <div className={CARD}>
        <h3 className="text-sm font-bold">{t('admin:linkRules.testTitle')}</h3>
        <div className="flex gap-3">
          <input value={testUrl} onChange={(e) => setTestUrl(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && check()}
            placeholder="https://…" className={INPUT} />
          <button onClick={check} className="rounded-md bg-brand-blue text-white text-sm font-semibold px-4 py-2">
            {t('admin:linkRules.test')}
          </button>
        </div>
        {result && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className={`px-2.5 py-1 rounded-full text-[11px] font-semibold ${LEVEL_STYLE[result.level]}`}>
              {t(`admin:linkRules.level.${result.level}`)} · {result.score}/100
            </span>
            <span className="text-slate-500">{result.final_domain || result.domain}</span>
            {result.reasons.map((r) => (
              <span key={r} className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[11px]">{r}</span>
            ))}
          </div>
        )}
      </div>

      <div className={CARD}>
        <div className="flex flex-wrap gap-3 items-center">
          <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder={t('admin:linkRules.search')}
            className={`${INPUT} md:max-w-xs`} />
          <select value={typeFilter} onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }} className={`${INPUT} md:max-w-[12rem]`}>
            <option value="">{t('admin:linkRules.all')}</option>
            <option value="block">{t('admin:linkRules.block')}</option>
            <option value="allow">{t('admin:linkRules.allow')}</option>
          </select>
          <span className="text-xs text-slate-500">{t('admin:linkRules.total', { count: total })}</span>
        </div>
        {rows.length === 0 ? (
          <p className="text-sm text-slate-500">{t('admin:linkRules.empty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="py-2">{t('admin:linkRules.col.domain')}</th>
                  <th>{t('admin:linkRules.col.type')}</th>
                  <th>{t('admin:linkRules.col.source')}</th>
                  <th>{t('admin:linkRules.col.note')}</th>
                  <th>{t('admin:linkRules.col.date')}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t border-slate-100 dark:border-white/5">
                    <td className="py-2 font-mono text-xs">{r.domain}</td>
                    <td>
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${r.type === 'block' ? 'bg-rose-100 text-rose-700' : 'bg-emerald-100 text-emerald-700'}`}>
                        {t(`admin:linkRules.${r.type}`)}
                      </span>
                    </td>
                    <td>{t(`admin:linkRules.src.${r.source}`, { defaultValue: r.source })}</td>
                    <td className="text-slate-500">{r.note || '—'}</td>
                    <td className="text-slate-500">{fmt(r.created_at)}</td>
                    <td className="text-right">
                      <button onClick={() => setToDelete(r)} className="text-rose-600 text-xs font-semibold">
                        {t('admin:linkRules.delete')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {pages > 1 && (
          <div className="flex items-center gap-3 justify-end text-sm">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="px-3 py-1 rounded border disabled:opacity-40">‹</button>
            <span>{page} / {pages}</span>
            <button disabled={page >= pages} onClick={() => setPage(page + 1)} className="px-3 py-1 rounded border disabled:opacity-40">›</button>
          </div>
        )}
      </div>

      <ConfirmDialog
        isOpen={!!toDelete}
        title={t('admin:linkRules.confirmTitle')}
        description={t('admin:linkRules.confirmMsg', { domain: toDelete?.domain })}
        onConfirm={remove}
        onClose={() => setToDelete(null)}
      />
    </div>
  );
}
