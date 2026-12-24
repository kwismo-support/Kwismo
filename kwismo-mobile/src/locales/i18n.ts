import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import frCommon from './fr/common.json';
import frAuth from './fr/auth.json';
import frApp from './fr/app.json';
import frLegal from './fr/legal.json';

import enCommon from './en/common.json';
import enAuth from './en/auth.json';
import enApp from './en/app.json';
import enLegal from './en/legal.json';

type Dict = Record<string, any>;
const deepMerge = (...parts: Dict[]): Dict => {
  const out: Dict = {};
  for (const part of parts) {
    for (const [k, v] of Object.entries(part)) {
      out[k] =
        v && typeof v === 'object' && !Array.isArray(v) && out[k] && typeof out[k] === 'object'
          ? deepMerge(out[k], v)
          : v;
    }
  }
  return out;
};

const resources = {
  fr: {
    translation: deepMerge(frCommon, frAuth, frApp, { legal: frLegal }),
  },
  en: {
    translation: deepMerge(enCommon, enAuth, enApp, { legal: enLegal }),
  },
};

if (!i18n.isInitialized) {
  i18n.use(initReactI18next).init({
    compatibilityJSON: 'v3',
    resources,
    lng: 'fr',
    fallbackLng: 'fr',
    interpolation: {
      escapeValue: false,
    },
    react: {
      useSuspense: false,
    },
  });
}

export default i18n;
