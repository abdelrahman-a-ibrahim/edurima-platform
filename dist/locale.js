(() => {
  const root = document.documentElement;
  const dictionary = window.EdurimaArabic;
  const textNodes = [], attributes = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode, original = node.nodeValue;
    if (node.parentElement?.closest('script,style,#language-toggle')) continue;
    const key = original.trim();
    if (dictionary[key]) textNodes.push({node, original, key});
  }
  document.querySelectorAll('[aria-label],[title]').forEach(element => {
    for (const name of ['aria-label', 'title']) {
      const original = element.getAttribute(name);
      if (dictionary[original]) attributes.push({element, name, original});
    }
  });
  function t(text) { return root.lang === 'ar' ? dictionary[text] || text : text; }
  const languageButton = document.querySelector('#language-toggle');
  const themeButton = document.querySelector('#theme-toggle');
  function save(key, value) { try { localStorage.setItem(key, value); } catch (_) {} }
  function renderTheme() {
    const dark = root.dataset.theme === 'dark';
    themeButton.setAttribute('aria-pressed', String(dark));
    themeButton.setAttribute('aria-label', t(dark ? 'Switch to light mode' : 'Switch to dark mode'));
    themeButton.title = themeButton.getAttribute('aria-label');
  }
  function setLanguage(language) {
    root.lang = language === 'ar' ? 'ar' : 'en';
    root.dir = root.lang === 'ar' ? 'rtl' : 'ltr';
    textNodes.forEach(({node, original, key}) => { node.nodeValue = root.lang === 'ar' ? original.replace(key, dictionary[key]) : original; });
    attributes.forEach(({element, name, original}) => element.setAttribute(name, t(original)));
    document.title = t('Edurima — Under construction');
    languageButton.textContent = root.lang === 'ar' ? 'English' : 'العربية';
    languageButton.lang = root.lang === 'ar' ? 'en' : 'ar';
    languageButton.setAttribute('aria-label', root.lang === 'ar' ? 'Switch to English' : 'التبديل إلى العربية');
    save('edurima-language', root.lang);
    renderTheme();
    document.dispatchEvent(new Event('edurima:languagechange'));
  }
  window.EdurimaLocale = {t, get language() { return root.lang; }};
  languageButton.addEventListener('click', () => setLanguage(root.lang === 'ar' ? 'en' : 'ar'));
  themeButton.addEventListener('click', () => {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    save('edurima-theme', root.dataset.theme);
    renderTheme();
  });
  setLanguage(root.lang);
  delete root.dataset.localePending;
})();
