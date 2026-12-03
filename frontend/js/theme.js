/* Runs in <head> before the page paints, so nobody sees a flash of the wrong theme.
   Uses the visitor's saved choice, otherwise their device setting. */
(function () {
    var theme = null;
    try { theme = window.localStorage.getItem('sm-theme'); } catch (e) { theme = null; }
    if (theme !== 'dark' && theme !== 'light') {
        theme = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
    }
    document.documentElement.setAttribute('data-theme', theme);
})();
