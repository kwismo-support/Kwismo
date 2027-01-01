import { apiClient } from '@/shared/services/apiClient';

export type LinkLevel = 'safe' | 'suspicious' | 'dangerous';

export interface LinkCheckResult {
  level: LinkLevel;
  score: number;
  reasons: string[];
  domain: string;
}

/** Only scheme://host/path is sent: the query string can contain personal tokens. */
export function stripLink(raw: string): string {
  const v = raw.trim();
  const m = v.match(/^([a-z][a-z0-9+.-]*:\/\/[^/?#]+)([^?#]*)/i);
  if (m) return `${m[1]}${m[2]}`;
  const bare = v.match(/^([^/?#\s]+\.[^/?#\s]+)([^?#\s]*)/);
  return bare ? `https://${bare[1]}${bare[2]}` : '';
}

export const linksApi = {
  async check(rawUrl: string): Promise<LinkCheckResult | null> {
    const url = stripLink(rawUrl);
    if (!url) return null;
    const res = await apiClient.post('/links/check', { url });
    if (res.success && res.data) {
      return { level: res.data.level, score: res.data.score, reasons: res.data.reasons || [], domain: res.data.domain || '' };
    }
    return null;
  },
};
