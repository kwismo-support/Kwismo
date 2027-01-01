import { apiClient } from '@/shared/services/apiClient';
import i18next from 'i18next';
import type { SubscriptionPlanItem, FamilyMemberItem } from '../types/subscription.types';

export interface PaymentOptions {
  defaultCountry: string | null;
  selectedCountry: string | null;
  countries: { code: string; name: string; currency?: string | null }[];
  methods: { code: string; name: string }[];
  quote: { price: number; serviceFee: number; total: number; currency: string };
}

export const subscriptionsApi = {
  // Récupérer les formules actives configurées par l'administrateur
  getActivePlans: async (): Promise<SubscriptionPlanItem[]> => {
    const res = await apiClient.get('/plans/active');
    if (res.success && Array.isArray(res.data)) {
      return res.data;
    }
    return [];
  },

  // Abonnement actif côté serveur (source de vérité : paiement vérifié)
  getUserSubscription: async (): Promise<{ active: boolean; planCode: string | null; expirationDate: string | null } | null> => {
    const res = await apiClient.get('/subscriptions/me');
    if (res.success && res.data) {
      return { active: !!res.data.active, planCode: res.data.plan_code ?? null, expirationDate: res.data.date_fin ?? null };
    }
    return null;
  },

  // Détail du prix (frais de service éventuels inclus)
  getQuote: async (planId: string): Promise<{ price: number; serviceFee: number; total: number; currency: string } | null> => {
    const res = await apiClient.get(`/subscriptions/quote?plan_id=${encodeURIComponent(planId)}`);
    if (res.success && res.data) {
      return { price: res.data.price, serviceFee: res.data.service_fee, total: res.data.total, currency: res.data.currency };
    }
    return null;
  },

  // Pays proposés (défaut = pays du numéro du compte) + moyens de paiement du pays choisi
  getPaymentOptions: async (planId: string, country?: string | null): Promise<PaymentOptions | null> => {
    const q = `plan_id=${encodeURIComponent(planId)}${country ? `&country=${encodeURIComponent(country)}` : ''}`;
    const res = await apiClient.get(`/subscriptions/payment-options?${q}`);
    if (res.success && res.data) {
      const d = res.data;
      return {
        defaultCountry: d.default_country ?? null,
        selectedCountry: d.selected_country ?? null,
        countries: d.countries ?? [],
        methods: d.methods ?? [],
        quote: { price: d.quote.price, serviceFee: d.quote.service_fee, total: d.quote.total, currency: d.quote.currency },
      };
    }
    return null;
  },

  // Démarre un paiement : renvoie l'URL de la page de paiement
  subscribe: async (planId: string, country?: string | null): Promise<{ success: boolean; message: string; paymentId?: string; checkoutUrl?: string }> => {
    const res = await apiClient.post('/subscriptions/subscribe', { plan_id: planId, country: country || undefined });
    if (res.success && res.data?.checkout_url) {
      return { success: true, message: '', paymentId: res.data.payment_id, checkoutUrl: res.data.checkout_url };
    }
    return { success: false, message: res.message || i18next.t('msg.transactionFailed') };
  },

  // Statut d'un paiement (vérifié côté serveur)
  verifyPayment: async (paymentId: string): Promise<{ statut: 'pending' | 'success' | 'failed' | 'cancelled' | 'expired'; dateFin?: string | null } | null> => {
    const res = await apiClient.get(`/subscriptions/payments/${paymentId}`);
    if (res.success && res.data) {
      return { statut: res.data.statut, dateFin: res.data.date_fin };
    }
    return null;
  },

  // Gestion des membres du Pack Famille
  inviteMember: async (phoneNumber: string, name?: string): Promise<{ success: boolean; member?: FamilyMemberItem; message: string }> => {
    const res = await apiClient.post('/family/invite', { phone_number: phoneNumber, name });
    if (res.success) {
      return {
        success: true,
        member: res.data,
        message: res.message || i18next.t('msg.memberInvited'),
      };
    }
    return {
      success: false,
      message: res.message || i18next.t('msg.cannotInvite'),
    };
  },

  removeMember: async (memberId: string): Promise<boolean> => {
    const res = await apiClient.delete(`/family/members/${memberId}`);
    return res.success;
  },
};
