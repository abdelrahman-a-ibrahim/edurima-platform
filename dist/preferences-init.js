// Apply saved preferences before the page paints; storage may be unavailable.
(() => {
  let theme = 'light', language = 'en';
  try {
    theme = localStorage.getItem('edurima-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    language = localStorage.getItem('edurima-language') || 'en';
  } catch (_) {}
  document.documentElement.dataset.theme = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.lang = language === 'ar' ? 'ar' : 'en';
  document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr';
  if (language === 'ar') {
    document.documentElement.dataset.localePending = '';
    // If a locale asset fails, keep the page usable rather than permanently hidden.
    document.addEventListener('DOMContentLoaded', () => {
      if ('localePending' in document.documentElement.dataset) {
        document.documentElement.lang = 'en';
        document.documentElement.dir = 'ltr';
        delete document.documentElement.dataset.localePending;
      }
    }, {once: true});
  }
})();
