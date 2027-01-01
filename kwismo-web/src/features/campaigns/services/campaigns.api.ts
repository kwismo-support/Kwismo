import { apiClient } from '@/shared/lib/axios';

export type CampaignStatus = 'brouillon' | 'programmee' | 'en_cours' | 'publiee' | 'suspendue' | 'annulee' | 'archivee';
export type CampaignCategory = 'conseil' | 'promotion' | 'info' | 'alerte' | 'cybersecurite' | 'arnaque' | 'actualite' | 'mise_a_jour';
export type CampaignTrigger = 'manuel' | 'programme' | 'recurrent';
export type CampaignRecurrence = 'daily' | 'weekly' | 'monthly';
export type CampaignTarget = 'tous' | 'conditions' | 'utilisateurs';

export interface CampaignConditions {
  anciennete_min_jours?: number | null;
  anciennete_max_jours?: number | null;
  langue?: 'fr' | 'en' | null;
  avec_numero_protege?: boolean | null;
}

export interface CampaignInput {
  titre_fr: string;
  titre_en: string;
  corps_fr: string;
  corps_en: string;
  categorie: CampaignCategory;
  route: string | null;
  image_url: string | null;
  video_url: string | null;
  lien_url: string | null;
  lien_label_fr: string | null;
  lien_label_en: string | null;
  declencheur: CampaignTrigger;
  date_programmee: string | null;
  recurrence: CampaignRecurrence | null;
  heure_envoi: string | null;
  jours_semaine: number[];
  jour_du_mois: number | null;
  date_debut: string | null;
  date_fin: string | null;
  cible: CampaignTarget;
  conditions: CampaignConditions | null;
  utilisateurs_cibles: string[];
  canal_push: boolean;
  canal_in_app: boolean;
}

export interface Campaign extends CampaignInput {
  id: string;
  statut: CampaignStatus;
  prochain_envoi: string | null;
  dernier_envoi: string | null;
  nb_envois: number;
  nb_destinataires: number;
  created_at: string;
  updated_at: string;
}

export interface CampaignStats {
  nb_envois: number;
  destinataires_uniques: number;
  notifications_lues: number;
  taux_lecture: number;
  push_envoyes: number;
  push_echecs: number;
}

export type CampaignAction = 'publish' | 'schedule' | 'pause' | 'resume' | 'cancel' | 'archive' | 'duplicate' | 'test';

export type NewsScope = 'world' | 'africa' | 'cameroon';

export const campaignsApi = {
  async importNews(scope: NewsScope, limit = 5) {
    return (await apiClient.post<{ created: Campaign[]; skipped: number; used_ai: boolean }>(
      '/admin/campaigns/import-news', { scope, limit }, { timeout: 120000 })).data;
  },
  async list(params: { statut?: string; categorie?: string; q?: string; page?: number }) {
    const res = await apiClient.get<{ items: Campaign[]; total: number }>('/admin/campaigns', {
      params: { page_size: 50, ...params },
    });
    return res.data;
  },
  async create(data: CampaignInput) {
    return (await apiClient.post<Campaign>('/admin/campaigns', data)).data;
  },
  async update(id: string, data: CampaignInput) {
    return (await apiClient.put<Campaign>(`/admin/campaigns/${id}`, data)).data;
  },
  async remove(id: string) {
    await apiClient.delete(`/admin/campaigns/${id}`);
  },
  async action(id: string, action: CampaignAction) {
    return (await apiClient.post<Campaign>(`/admin/campaigns/${id}/${action}`)).data;
  },
  async stats(id: string) {
    return (await apiClient.get<CampaignStats>(`/admin/campaigns/${id}/stats`)).data;
  },
  async audience(data: CampaignInput) {
    return (await apiClient.post<{ total: number; echantillon: string[] }>('/admin/campaigns/audience-preview', data)).data;
  },
};
