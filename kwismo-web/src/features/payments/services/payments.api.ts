import { apiClient } from '@/shared/lib/axios';

/** Les secrets ne sont JAMAIS renvoyés par l'API : uniquement des valeurs masquées. */
export interface PaymentSettings {
  configured: boolean;
  environment: 'live' | 'sandbox' | null;
  api_key_masked: string | null;
  webhook_secret_masked: string | null;
  currency: string;
  return_url: string | null;
  webhook_url: string;
  updated_at: string | null;
}

export interface PaymentSettingsInput {
  api_key?: string;
  webhook_secret?: string;
  currency: string;
  return_url: string | null;
}

export interface PaymentRow {
  id: string;
  user_id: string;
  plan_code: string;
  montant: number;
  frais: number;
  frais_payeur: string | null;
  total: number | null;
  pays: string | null;
  devise: string;
  statut: 'pending' | 'success' | 'failed' | 'cancelled' | 'expired';
  environnement: string | null;
  date_creation: string;
  date_paiement: string | null;
}

export interface FeeRule {
  id?: string;
  label: string;
  enabled: boolean;
  countries: string[]; // ISO2 ; vide = tous les pays
  payer: 'user' | 'company';
  kind: 'percent' | 'fixed';
  value: number;
  min_fee: number | null;
  max_fee: number | null;
}

export const paymentsApi = {
  async getFees() {
    return (await apiClient.get<{ rules: FeeRule[]; groups: Record<string, string[]> }>('/admin/payment-fees')).data;
  },
  async saveFees(rules: FeeRule[]) {
    return (await apiClient.put<{ rules: FeeRule[]; groups: Record<string, string[]> }>('/admin/payment-fees', { rules })).data;
  },
  async previewFee(amount: number, country?: string) {
    return (await apiClient.get<{ rule_id: string | null; payer: string; fee: number; total: number }>(
      '/admin/payment-fees/preview', { params: { amount, country: country || undefined } })).data;
  },
  async get() {
    return (await apiClient.get<PaymentSettings>('/admin/payment-settings')).data;
  },
  async save(data: PaymentSettingsInput) {
    return (await apiClient.put<PaymentSettings>('/admin/payment-settings', data)).data;
  },
  async reset() {
    await apiClient.delete('/admin/payment-settings');
  },
  async test() {
    return (await apiClient.post<{ ok: boolean; environment: string | null; message: string }>('/admin/payment-settings/test')).data;
  },
  async list(statut?: string) {
    return (await apiClient.get<{ items: PaymentRow[]; total: number }>('/admin/payments', {
      params: { page_size: 20, statut: statut || undefined },
    })).data;
  },
};
