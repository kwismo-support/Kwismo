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
  devise: string;
  statut: 'pending' | 'success' | 'failed' | 'cancelled' | 'expired';
  environnement: string | null;
  date_creation: string;
  date_paiement: string | null;
}

export const paymentsApi = {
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
