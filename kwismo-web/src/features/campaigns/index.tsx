import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Icon } from '@iconify/react';
import { PageHeader, KpiCard } from '@/shared/components';
import { toast } from '@/shared/store/toastStore';
import { ConfirmDialog } from '@/shared/components/ConfirmDialog';
import { Dialog } from '@/shared/ui/dialog';
import {
  campaignsApi,
  type Campaign,
  type CampaignAction,
  type CampaignInput,
  type CampaignStats,
  type CampaignStatus,
  type NewsScope,
} from './services/campaigns.api';
import { CampaignFormModal } from './components/CampaignFormModal';

const STATUSES: CampaignStatus[] = ['brouillon', 'programmee', 'en_cours', 'publiee', 'suspendue', 'annulee', 'archivee'];

const STATUS_STYLE: Record<CampaignStatus, string> = {
  brouillon: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  programmee: 'bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300',
  en_cours: 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
  publiee: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
  suspendue: 'bg-orange-100 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300',
  annulee: 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300',
  archivee: 'bg-slate-200 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
};

// Quelles actions sont proposées selon l'état de la campagne.
const ACTIONS: Record<CampaignStatus, CampaignAction[]> = {
  brouillon: ['publish', 'schedule', 'test', 'duplicate', 'cancel'],
  programmee: ['publish', 'pause', 'test', 'duplicate', 'cancel'],
  en_cours: [],
  publiee: ['duplicate', 'archive'],
  suspendue: ['resume', 'publish', 'duplicate', 'cancel'],
  annulee: ['duplicate', 'archive'],
  archivee: ['duplicate'],
};
const ACTION_ICON: Record<CampaignAction, string> = {
  publish: 'solar:plain-bold', schedule: 'solar:calendar-add-bold', pause: 'solar:pause-circle-bold',
  resume: 'solar:play-circle-bold', cancel: 'solar:close-circle-bold', archive: 'solar:archive-bold',
  duplicate: 'solar:copy-bold', test: 'solar:test-tube-bold',
};

export default function CampaignsPage() {
  const { t, i18n } = useTranslation(['admin', 'common']);
  const lang = i18n.language?.startsWith('en') ? 'en' : 'fr';

  const [items, setItems] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<CampaignStatus | ''>('');
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Campaign | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [confirm, setConfirm] = useState<{ c: Campaign; kind: 'cancel' | 'delete' | 'publish' } | null>(null);
  const [busy, setBusy] = useState(false);
  const [newsScope, setNewsScope] = useState<NewsScope>('cameroon');
  const [importing, setImporting] = useState(false);
  const [stats, setStats] = useState<{ c: Campaign; s: CampaignStats } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await campaignsApi.list({ statut: filter || undefined, q: query || undefined });
      setItems(res.items);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t('admin:campaigns.genericError'));
    } finally {
      setLoading(false);
    }
  }, [filter, query, t]);

  useEffect(() => {
    const id = setTimeout(load, 250);
    return () => clearTimeout(id);
  }, [load]);

  const save = async (data: CampaignInput) => {
    if (editing) await campaignsApi.update(editing.id, data);
    else await campaignsApi.create(data);
    toast.success(t('admin:campaigns.saved'));
    await load();
  };

  const run = async (c: Campaign, action: CampaignAction) => {
    if (action === 'cancel' || action === 'publish') {
      setConfirm({ c, kind: action });
      return;
    }
    await doAction(c, action);
  };

  const doAction = async (c: Campaign, action: CampaignAction) => {
    setBusy(true);
    try {
      await campaignsApi.action(c.id, action);
      toast.success(t(`admin:campaigns.done.${action}`));
      await load();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t('admin:campaigns.genericError'));
    } finally {
      setBusy(false);
    }
  };

  const confirmed = async () => {
    if (!confirm) return;
    const { c, kind } = confirm;
    setConfirm(null);
    if (kind === 'delete') {
      setBusy(true);
      try {
        await campaignsApi.remove(c.id);
        toast.success(t('admin:campaigns.done.delete'));
        await load();
      } catch (e: any) {
        toast.error(e?.response?.data?.detail || t('admin:campaigns.genericError'));
      } finally {
        setBusy(false);
      }
    } else {
      await doAction(c, kind);
    }
  };

  const importNews = async () => {
    setImporting(true);
    try {
      const r = await campaignsApi.importNews(newsScope, 5);
      toast.success(t('admin:campaigns.news.done', { count: r.created.length, skipped: r.skipped }));
      await load();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t('admin:campaigns.genericError'));
    } finally {
      setImporting(false);
    }
  };

  const openStats = async (c: Campaign) => {
    try {
      setStats({ c, s: await campaignsApi.stats(c.id) });
    } catch {
      toast.error(t('admin:campaigns.genericError'));
    }
  };

  const fmt = (iso: string | null) =>
    iso ? new Date(iso).toLocaleString(lang === 'en' ? 'en-GB' : 'fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—';
  const count = (s: CampaignStatus) => items.filter((i) => i.statut === s).length;

  return (
    <div className="space-y-6 font-body pb-12">
      <PageHeader
        title={t('admin:campaigns.pageTitle')}
        subtitle={t('admin:campaigns.pageSubtitle')}
        actions={[{
          label: t('admin:campaigns.createButton'),
          onClick: () => { setEditing(null); setFormOpen(true); },
          icon: 'solar:add-circle-bold',
          variant: 'primary',
        }]}
      />

      <div className="bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm p-4 flex flex-wrap items-center gap-3">
        <Icon icon="solar:magic-stick-3-bold-duotone" className="text-2xl text-brand-blue" />
        <div className="flex-1 min-w-[220px]">
          <div className="text-sm font-semibold">{t('admin:campaigns.news.title')}</div>
          <div className="text-[11px] text-slate-500">{t('admin:campaigns.news.help')}</div>
        </div>
        <select value={newsScope} onChange={(e) => setNewsScope(e.target.value as NewsScope)}
          className="rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-3 py-1.5 text-xs">
          {(['cameroon', 'africa', 'world'] as NewsScope[]).map((sc) => (
            <option key={sc} value={sc}>{t(`admin:campaigns.news.scope.${sc}`)}</option>
          ))}
        </select>
        <button type="button" disabled={importing} onClick={importNews}
          className="px-4 py-2 rounded-md text-xs font-semibold bg-brand-blue text-white disabled:opacity-50">
          {importing ? t('admin:campaigns.news.loading') : t('admin:campaigns.news.button')}
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard title={t('admin:campaigns.status.brouillon')} value={count('brouillon')} icon="solar:document-text-bold-duotone" color="text-slate-500 bg-slate-500/10" />
        <KpiCard title={t('admin:campaigns.status.programmee')} value={count('programmee')} icon="solar:calendar-bold-duotone" color="text-brand-blue bg-brand-blue/10" />
        <KpiCard title={t('admin:campaigns.status.publiee')} value={count('publiee')} icon="solar:check-circle-bold-duotone" color="text-emerald-500 bg-emerald-500/10" />
        <KpiCard title={t('admin:campaigns.status.suspendue')} value={count('suspendue')} icon="solar:pause-circle-bold-duotone" color="text-orange-500 bg-orange-500/10" />
      </div>

      <div className="bg-white dark:bg-brand-darkBg rounded-xl border border-slate-200 dark:border-white/10 shadow-sm overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-white/10 flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap gap-1.5">
            {(['', ...STATUSES] as const).map((s) => (
              <button key={s || 'all'} onClick={() => setFilter(s)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition ${filter === s ? 'bg-brand-blue text-white border-brand-blue' : 'border-slate-300 dark:border-white/15 text-slate-600 dark:text-slate-300'}`}>
                {s ? t(`admin:campaigns.status.${s}`) : t('admin:campaigns.all')}
              </button>
            ))}
          </div>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('admin:campaigns.search')}
            className="ml-auto w-56 rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-3 py-1.5 text-xs outline-none focus:ring-1 focus:ring-brand-blue" />
        </div>

        {loading ? (
          <div className="py-16 text-center text-slate-500">
            <Icon icon="solar:refresh-circle-bold" className="text-3xl animate-spin mx-auto mb-2 text-brand-blue" />
          </div>
        ) : items.length === 0 ? (
          <div className="py-16 text-center text-slate-500">
            <Icon icon="solar:bell-off-bold-duotone" className="text-4xl mx-auto mb-2 opacity-50" />
            <p className="text-base font-semibold text-slate-700 dark:text-slate-300">{t('admin:campaigns.empty')}</p>
            <p className="text-xs text-slate-400 mt-1">{t('admin:campaigns.emptyDesc')}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-white/10">
                <tr>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thCampaign')}</th>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thTrigger')}</th>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thAudience')}</th>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thNext')}</th>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thSent')}</th>
                  <th className="py-3 px-4 font-semibold">{t('admin:campaigns.thStatus')}</th>
                  <th className="py-3 px-4 font-semibold text-right">{t('common:actions.label')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {items.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                    <td className="py-3 px-4 max-w-xs">
                      <div className="font-semibold text-slate-900 dark:text-white truncate">{lang === 'en' ? c.titre_en : c.titre_fr}</div>
                      <div className="text-[11px] text-slate-500 line-clamp-1">{lang === 'en' ? c.corps_en : c.corps_fr}</div>
                      <span className="text-[10px] text-brand-blue font-semibold">{t(`admin:campaigns.category.${c.categorie}`)}</span>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      {t(`admin:campaigns.trigger.${c.declencheur}`)}
                      {c.declencheur === 'recurrent' && c.recurrence && <div className="text-[11px] text-slate-500">{t(`admin:campaigns.recurrence.${c.recurrence}`)} • {c.heure_envoi}</div>}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">{t(`admin:campaigns.target.${c.cible}`)}</td>
                    <td className="py-3 px-4 whitespace-nowrap">{c.statut === 'programmee' ? fmt(c.prochain_envoi) : '—'}</td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <button className="underline decoration-dotted" onClick={() => openStats(c)}>
                        {c.nb_envois}× / {c.nb_destinataires}
                      </button>
                      <div className="text-[11px] text-slate-400">{fmt(c.dernier_envoi)}</div>
                    </td>
                    <td className="py-3 px-4">
                      <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-bold ${STATUS_STYLE[c.statut]}`}>
                        {t(`admin:campaigns.status.${c.statut}`)}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex justify-end flex-wrap gap-1">
                        {['brouillon', 'suspendue', 'programmee'].includes(c.statut) && (
                          <button title={t('admin:campaigns.edit')} onClick={() => { setEditing(c); setFormOpen(true); }}
                            className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800">
                            <Icon icon="solar:pen-bold" className="text-base text-slate-500" />
                          </button>
                        )}
                        {ACTIONS[c.statut].map((a) => (
                          <button key={a} title={t(`admin:campaigns.action.${a}`)} disabled={busy} onClick={() => run(c, a)}
                            className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40">
                            <Icon icon={ACTION_ICON[a]} className="text-base text-brand-blue" />
                          </button>
                        ))}
                        {['brouillon', 'annulee', 'archivee'].includes(c.statut) && (
                          <button title={t('common:actions.delete')} onClick={() => setConfirm({ c, kind: 'delete' })}
                            className="p-1.5 rounded-md hover:bg-rose-50 dark:hover:bg-rose-950/30">
                            <Icon icon="solar:trash-bin-trash-bold" className="text-base text-rose-500" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <CampaignFormModal open={formOpen} initial={editing} onClose={() => { setFormOpen(false); setEditing(null); }} onSave={save} />

      <ConfirmDialog
        isOpen={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        onConfirm={confirmed}
        title={confirm ? t(`admin:campaigns.confirm.${confirm.kind}Title`) : ''}
        description={confirm ? t(`admin:campaigns.confirm.${confirm.kind}Desc`) : ''}
        variant={confirm?.kind === 'publish' ? 'warning' : 'danger'}
        isLoading={busy}
      />

      <Dialog open={Boolean(stats)} onClose={() => setStats(null)} title={t('admin:campaigns.statsTitle')} className="max-w-md">
        {stats && (
          <div className="grid grid-cols-2 gap-3 py-2 text-xs">
            {([
              ['statSends', stats.s.nb_envois], ['statUsers', stats.s.destinataires_uniques],
              ['statRead', stats.s.notifications_lues], ['statReadRate', `${Math.round(stats.s.taux_lecture * 100)}%`],
              ['statPushOk', stats.s.push_envoyes], ['statPushFail', stats.s.push_echecs],
            ] as const).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-slate-200 dark:border-white/10 p-3">
                <div className="text-slate-500">{t(`admin:campaigns.${k}`)}</div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{v}</div>
              </div>
            ))}
          </div>
        )}
      </Dialog>
    </div>
  );
}
