import { apiClient } from '@/shared/lib/axios';

export interface LinkRule {
  id: string;
  domain: string;
  type: 'block' | 'allow';
  source: string;
  note: string | null;
  created_at: string;
}

export interface LinkCheckResult {
  level: 'safe' | 'suspicious' | 'dangerous';
  score: number;
  reasons: string[];
  domain: string;
  final_domain: string | null;
}

export const linkRulesApi = {
  async list(params: { page: number; page_size: number; q?: string; type?: string }) {
    return (await apiClient.get<{ items: LinkRule[]; total: number }>('/admin/link-rules', { params })).data;
  },
  async add(body: { domain: string; type: 'block' | 'allow'; note?: string | null }) {
    return (await apiClient.post<LinkRule>('/admin/link-rules', body)).data;
  },
  async remove(id: string) {
    await apiClient.delete(`/admin/link-rules/${id}`);
  },
  async syncFeeds() {
    return (await apiClient.post<{ added: number; skipped: number; sources: string[] }>('/admin/link-rules/sync-feeds')).data;
  },
  async check(url: string) {
    return (await apiClient.post<LinkCheckResult>('/links/check', { url })).data;
  },
};
