/* readpaper · appearance: home banner & page background */
const DEFAULT_HOME = '/assets/banners/aurora.jpg';
const DEFAULT_LOGO = '/assets/banners/logo.svg';

export function applyAppearance(config) {
  const app = (config && config.appearance) || {};
  const home = app.home_bg || DEFAULT_HOME;
  document.documentElement.style.setProperty('--home-bg', `url("${home}")`);
  const logo = app.logo || DEFAULT_LOGO;
  const logoEl = document.getElementById('brandLogo');
  const favicon = document.getElementById('favicon');
  if (logoEl) logoEl.src = logo;
  if (favicon) favicon.href = logo;
  const page = app.page_bg || '';
  if (page) {
    document.documentElement.style.setProperty('--page-bg', `url("${page}")`);
    document.body.classList.add('has-page-bg');
  } else {
    document.documentElement.style.removeProperty('--page-bg');
    document.body.classList.remove('has-page-bg');
  }
}
