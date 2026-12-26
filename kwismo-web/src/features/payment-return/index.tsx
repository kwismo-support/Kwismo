import { useTranslation } from 'react-i18next';
import { Icon } from '@iconify/react';

/** Page publique affichée par SasPay après paiement (ne contient aucune donnée sensible). */
export default function PaymentReturnPage() {
  const { t } = useTranslation('admin');
  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-slate-50 dark:bg-brand-darkBg">
      <div className="max-w-sm text-center space-y-3">
        <Icon icon="solar:check-circle-bold-duotone" className="text-6xl text-emerald-500 mx-auto" />
        <h1 className="text-xl font-bold">{t('payments.returnTitle')}</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">{t('payments.returnBody')}</p>
      </div>
    </div>
  );
}
