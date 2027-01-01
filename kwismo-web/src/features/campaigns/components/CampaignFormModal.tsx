import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Icon } from '@iconify/react';
import { Dialog } from '@/shared/ui/dialog';
import { Button } from '@/shared/ui/button';
import { Input } from '@/shared/ui/input';
import {
  campaignsApi,
  type Campaign,
  type CampaignInput,
} from '../services/campaigns.api';

const EMPTY: CampaignInput = {
  titre_fr: '', titre_en: '', corps_fr: '', corps_en: '',
  categorie: 'info', route: null,
  image_url: null, video_url: null, lien_url: null, lien_label_fr: null, lien_label_en: null,
  declencheur: 'manuel', date_programmee: null, recurrence: null, heure_envoi: null,
  jours_semaine: [], jour_du_mois: null, date_debut: null, date_fin: null,
  cible: 'tous', conditions: null, utilisateurs_cibles: [],
  canal_push: true, canal_in_app: true,
};

const ROUTES = ['', '/(app)', '/(app)/plans', '/(app)/verify', '/(app)/report', '/(app)/notifications', '/(app)/profile'];
const cls = 'w-full rounded-md border border-slate-300 dark:border-white/15 bg-white dark:bg-brand-darkBg px-3 py-2 text-xs focus:ring-1 focus:ring-brand-blue outline-none';
const lbl = 'block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1';

// Les <input type="datetime-local"> manipulent l'heure locale du navigateur ; l'API attend de l'ISO UTC.
const toLocalInput = (iso: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const fromLocalInput = (v: string) => (v ? new Date(v).toISOString() : null);

interface Props {
  open: boolean;
  initial: Campaign | null;
  onClose: () => void;
  onSave: (data: CampaignInput) => Promise<void>;
}

export function CampaignFormModal({ open, initial, onClose, onSave }: Props) {
  const { t } = useTranslation(['admin', 'common']);
  const [form, setForm] = useState<CampaignInput>(EMPTY);
  const [usersText, setUsersText] = useState('');
  const [audience, setAudience] = useState<{ total: number; echantillon: string[] } | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const set = <K extends keyof CampaignInput>(k: K, v: CampaignInput[K]) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => {
    if (!open) return;
    const base: CampaignInput = initial ? { ...EMPTY, ...initial } : EMPTY;
    setForm(base);
    setUsersText((base.utilisateurs_cibles || []).join('\n'));
    setAudience(null);
    setError('');
  }, [open, initial]);

  const payload = (): CampaignInput => ({
    ...form,
    utilisateurs_cibles: form.cible === 'utilisateurs'
      ? usersText.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean)
      : [],
    conditions: form.cible === 'conditions' ? form.conditions || {} : null,
  });

  const cond = form.conditions || {};
  const setCond = (patch: Record<string, unknown>) => set('conditions', { ...cond, ...patch });

  const previewAudience = async () => {
    try {
      setAudience(await campaignsApi.audience(payload()));
    } catch (e: any) {
      setError(e?.response?.data?.detail || t('admin:campaigns.genericError'));
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await onSave(payload());
      onClose();
    } catch (err: any) {
      const d = err?.response?.data?.detail;
      setError(typeof d === 'string' ? d : t('admin:campaigns.genericError'));
    } finally {
      setSaving(false);
    }
  };

  const days = [1, 2, 3, 4, 5, 6, 7];
  const toggleDay = (d: number) =>
    set('jours_semaine', form.jours_semaine.includes(d) ? form.jours_semaine.filter((x) => x !== d) : [...form.jours_semaine, d]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={initial ? t('admin:campaigns.editTitle') : t('admin:campaigns.createTitle')}
      className="max-w-3xl max-h-[92vh] overflow-y-auto"
    >
      <form onSubmit={submit} className="space-y-5 py-2 font-body">
        {error && (
          <div className="p-3 text-xs bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300 rounded-lg border border-rose-200 dark:border-rose-800 flex items-center gap-2">
            <Icon icon="solar:danger-triangle-bold" className="text-base shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* 1. Contenu bilingue */}
        <section className="space-y-3">
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">{t('admin:campaigns.sectionContent')}</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(['fr', 'en'] as const).map((l) => (
              <div key={l} className="space-y-2 rounded-lg border border-slate-200 dark:border-white/10 p-3">
                <span className="text-[11px] font-bold text-brand-blue">{l === 'fr' ? 'Français' : 'English'}</span>
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldTitle')} *</label>
                  <Input value={l === 'fr' ? form.titre_fr : form.titre_en} maxLength={120}
                    onChange={(e) => set(l === 'fr' ? 'titre_fr' : 'titre_en', e.target.value)} />
                </div>
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldBody')} *</label>
                  <textarea className={cls} rows={4} maxLength={1000}
                    value={l === 'fr' ? form.corps_fr : form.corps_en}
                    onChange={(e) => set(l === 'fr' ? 'corps_fr' : 'corps_en', e.target.value)} />
                </div>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className={lbl}>{t('admin:campaigns.fieldCategory')}</label>
              <select className={cls} value={form.categorie} onChange={(e) => set('categorie', e.target.value as any)}>
                {['cybersecurite', 'arnaque', 'actualite', 'conseil', 'promotion', 'info', 'alerte', 'mise_a_jour'].map((c) => (
                  <option key={c} value={c}>{t(`admin:campaigns.category.${c}`)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className={lbl}>{t('admin:campaigns.fieldRoute')}</label>
              <select className={cls} value={form.route || ''} onChange={(e) => set('route', e.target.value || null)}>
                {ROUTES.map((r) => (
                  <option key={r} value={r}>{r ? t(`admin:campaigns.route.${r}`) : t('admin:campaigns.route.none')}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 dark:border-white/10 p-3 space-y-3">
            <div>
              <div className="text-xs font-semibold">{t('admin:campaigns.mediaTitle')}</div>
              <div className="text-[11px] text-slate-500">{t('admin:campaigns.mediaHelp')}</div>
            </div>
            <div>
              <label className={lbl}>{t('admin:campaigns.imageUrl')}</label>
              <input className={cls} placeholder="https://…/image.jpg" value={form.image_url || ''} onChange={(e) => set('image_url', e.target.value.trim() || null)} />
              {form.image_url && /^https:\/\//i.test(form.image_url) && (
                <img src={form.image_url} alt="" className="mt-2 max-h-32 rounded-md border border-slate-200 dark:border-white/10" />
              )}
            </div>
            <div>
              <label className={lbl}>{t('admin:campaigns.videoUrl')}</label>
              <input className={cls} placeholder="https://youtu.be/… ou https://…/video.mp4" value={form.video_url || ''} onChange={(e) => set('video_url', e.target.value.trim() || null)} />
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="md:col-span-1">
                <label className={lbl}>{t('admin:campaigns.linkUrl')}</label>
                <input className={cls} placeholder="https://kwismo.com/…" value={form.lien_url || ''} onChange={(e) => set('lien_url', e.target.value.trim() || null)} />
              </div>
              <div>
                <label className={lbl}>{t('admin:campaigns.linkLabelFr')}</label>
                <input className={cls} maxLength={60} value={form.lien_label_fr || ''} onChange={(e) => set('lien_label_fr', e.target.value || null)} />
              </div>
              <div>
                <label className={lbl}>{t('admin:campaigns.linkLabelEn')}</label>
                <input className={cls} maxLength={60} value={form.lien_label_en || ''} onChange={(e) => set('lien_label_en', e.target.value || null)} />
              </div>
            </div>
          </div>
          <div className="flex flex-wrap gap-5">
            <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
              <input type="checkbox" checked={form.canal_in_app} onChange={(e) => set('canal_in_app', e.target.checked)} />
              {t('admin:campaigns.channelInApp')}
            </label>
            <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
              <input type="checkbox" checked={form.canal_push} onChange={(e) => set('canal_push', e.target.checked)} />
              {t('admin:campaigns.channelPush')}
            </label>
          </div>
        </section>

        {/* 2. Déclenchement */}
        <section className="space-y-3 border-t border-slate-200 dark:border-white/10 pt-4">
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">{t('admin:campaigns.sectionTrigger')}</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {(['manuel', 'programme', 'recurrent'] as const).map((d) => (
              <button type="button" key={d} onClick={() => set('declencheur', d)}
                className={`rounded-lg border p-3 text-left text-xs transition ${form.declencheur === d ? 'border-brand-blue bg-brand-blue/10' : 'border-slate-200 dark:border-white/10'}`}>
                <div className="font-bold text-slate-900 dark:text-white">{t(`admin:campaigns.trigger.${d}`)}</div>
                <div className="text-slate-500 mt-0.5">{t(`admin:campaigns.trigger.${d}Desc`)}</div>
              </button>
            ))}
          </div>

          {form.declencheur === 'programme' && (
            <div>
              <label className={lbl}>{t('admin:campaigns.fieldDate')} *</label>
              <input type="datetime-local" className={cls} value={toLocalInput(form.date_programmee)}
                onChange={(e) => set('date_programmee', fromLocalInput(e.target.value))} />
            </div>
          )}

          {form.declencheur === 'recurrent' && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldRecurrence')} *</label>
                  <select className={cls} value={form.recurrence || ''} onChange={(e) => set('recurrence', (e.target.value || null) as any)}>
                    <option value="">—</option>
                    {['daily', 'weekly', 'monthly'].map((r) => <option key={r} value={r}>{t(`admin:campaigns.recurrence.${r}`)}</option>)}
                  </select>
                </div>
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldTime')} *</label>
                  <input type="time" className={cls} value={form.heure_envoi || ''} onChange={(e) => set('heure_envoi', e.target.value || null)} />
                  <p className="text-[10px] text-slate-400 mt-1">{t('admin:campaigns.timezoneNote')}</p>
                </div>
                {form.recurrence === 'monthly' && (
                  <div>
                    <label className={lbl}>{t('admin:campaigns.fieldDayOfMonth')} *</label>
                    <Input type="number" min={1} max={31} value={form.jour_du_mois ?? ''} onChange={(e) => set('jour_du_mois', parseInt(e.target.value, 10) || null)} />
                  </div>
                )}
              </div>
              {form.recurrence === 'weekly' && (
                <div className="flex flex-wrap gap-2">
                  {days.map((d) => (
                    <button type="button" key={d} onClick={() => toggleDay(d)}
                      className={`px-3 py-1.5 rounded-md border text-xs font-semibold ${form.jours_semaine.includes(d) ? 'bg-brand-blue text-white border-brand-blue' : 'border-slate-300 dark:border-white/15'}`}>
                      {t(`admin:campaigns.day.${d}`)}
                    </button>
                  ))}
                </div>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldStart')}</label>
                  <input type="datetime-local" className={cls} value={toLocalInput(form.date_debut)} onChange={(e) => set('date_debut', fromLocalInput(e.target.value))} />
                </div>
                <div>
                  <label className={lbl}>{t('admin:campaigns.fieldEnd')}</label>
                  <input type="datetime-local" className={cls} value={toLocalInput(form.date_fin)} onChange={(e) => set('date_fin', fromLocalInput(e.target.value))} />
                </div>
              </div>
            </div>
          )}
        </section>

        {/* 3. Ciblage */}
        <section className="space-y-3 border-t border-slate-200 dark:border-white/10 pt-4">
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">{t('admin:campaigns.sectionAudience')}</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {(['tous', 'conditions', 'utilisateurs'] as const).map((c) => (
              <button type="button" key={c} onClick={() => set('cible', c)}
                className={`rounded-lg border p-3 text-left text-xs transition ${form.cible === c ? 'border-brand-blue bg-brand-blue/10' : 'border-slate-200 dark:border-white/10'}`}>
                <div className="font-bold text-slate-900 dark:text-white">{t(`admin:campaigns.target.${c}`)}</div>
                <div className="text-slate-500 mt-0.5">{t(`admin:campaigns.target.${c}Desc`)}</div>
              </button>
            ))}
          </div>

          {form.cible === 'conditions' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-slate-50 dark:bg-slate-800/40 p-3 rounded-lg border border-slate-200 dark:border-white/10">
              <div>
                <label className={lbl}>{t('admin:campaigns.condNewerThan')}</label>
                <Input type="number" min={0} placeholder="30" value={cond.anciennete_max_jours ?? ''}
                  onChange={(e) => setCond({ anciennete_max_jours: e.target.value === '' ? null : parseInt(e.target.value, 10) })} />
              </div>
              <div>
                <label className={lbl}>{t('admin:campaigns.condOlderThan')}</label>
                <Input type="number" min={0} placeholder="365" value={cond.anciennete_min_jours ?? ''}
                  onChange={(e) => setCond({ anciennete_min_jours: e.target.value === '' ? null : parseInt(e.target.value, 10) })} />
              </div>
              <div>
                <label className={lbl}>{t('admin:campaigns.condLanguage')}</label>
                <select className={cls} value={cond.langue || ''} onChange={(e) => setCond({ langue: e.target.value || null })}>
                  <option value="">{t('admin:campaigns.any')}</option>
                  <option value="fr">Français</option>
                  <option value="en">English</option>
                </select>
              </div>
              <div>
                <label className={lbl}>{t('admin:campaigns.condProtected')}</label>
                <select className={cls} value={cond.avec_numero_protege === true ? 'yes' : cond.avec_numero_protege === false ? 'no' : ''}
                  onChange={(e) => setCond({ avec_numero_protege: e.target.value === 'yes' ? true : e.target.value === 'no' ? false : null })}>
                  <option value="">{t('admin:campaigns.any')}</option>
                  <option value="yes">{t('admin:campaigns.condProtectedYes')}</option>
                  <option value="no">{t('admin:campaigns.condProtectedNo')}</option>
                </select>
              </div>
            </div>
          )}

          {form.cible === 'utilisateurs' && (
            <div>
              <label className={lbl}>{t('admin:campaigns.fieldUsers')}</label>
              <textarea className={cls} rows={4} value={usersText} onChange={(e) => setUsersText(e.target.value)}
                placeholder="user@example.com&#10;clx123abc..." />
            </div>
          )}

          <div className="flex items-center gap-3">
            <Button type="button" variant="outline" onClick={previewAudience}>
              <Icon icon="solar:eye-bold" className="mr-1" /> {t('admin:campaigns.previewAudience')}
            </Button>
            {audience && (
              <span className="text-xs text-slate-600 dark:text-slate-300">
                <b>{audience.total}</b> {t('admin:campaigns.recipients')}
                {audience.echantillon.length > 0 && <> — {audience.echantillon.join(', ')}…</>}
              </span>
            )}
          </div>
        </section>

        <div className="flex justify-end gap-3 pt-3 border-t border-slate-200 dark:border-white/10">
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>{t('common:actions.cancel')}</Button>
          <Button type="submit" disabled={saving} className="bg-brand-blue text-white">
            {saving && <Icon icon="solar:refresh-circle-bold" className="animate-spin text-base mr-1" />}
            {t('admin:campaigns.saveDraft')}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
