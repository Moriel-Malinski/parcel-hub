// Languages. Texts live in /locales/<code>.json; English is the base and the fallback.
// To add a language: copy locales/en.json, translate the values, and add a line here.
window.LANGS = [
  { code: "en", name: "English", dir: "ltr", locale: "en-GB" },
  { code: "he", name: "עברית", dir: "rtl", locale: "he-IL" },
  { code: "ar", name: "العربية", dir: "rtl", locale: "ar" },
  { code: "ru", name: "Русский", dir: "ltr", locale: "ru-RU" },
  { code: "uk", name: "Українська", dir: "ltr", locale: "uk-UA" },
  { code: "es", name: "Español", dir: "ltr", locale: "es-ES" },
  { code: "fr", name: "Français", dir: "ltr", locale: "fr-FR" },
  { code: "de", name: "Deutsch", dir: "ltr", locale: "de-DE" },
  { code: "it", name: "Italiano", dir: "ltr", locale: "it-IT" },
  { code: "pt", name: "Português", dir: "ltr", locale: "pt-BR" },
  { code: "tr", name: "Türkçe", dir: "ltr", locale: "tr-TR" },
  { code: "hi", name: "हिन्दी", dir: "ltr", locale: "hi-IN" },
  { code: "zh", name: "中文", dir: "ltr", locale: "zh-CN" },
  { code: "ja", name: "日本語", dir: "ltr", locale: "ja-JP" },
  { code: "ko", name: "한국어", dir: "ltr", locale: "ko-KR" },
];

window.I18N = {
  dicts: {},
  async load(code) {
    if (this.dicts[code]) return this.dicts[code];
    const res = await fetch(`/locales/${code}.json`, { cache: "no-cache" });
    if (!res.ok) throw new Error(`Missing language ${code}`);
    this.dicts[code] = await res.json();
    return this.dicts[code];
  },
  meta(code) {
    return window.LANGS.find((l) => l.code === code) || window.LANGS[0];
  },
};
