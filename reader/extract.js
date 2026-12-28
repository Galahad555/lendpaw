(function () {
  function txt(e) { return e ? e.textContent.replace(/\s+/g, ' ').trim() : ''; }
  var cards = document.querySelectorAll('li.ui-search-layout__item');
  if (!cards.length) cards = document.querySelectorAll('.poly-card, .ui-search-result');
  var items = [];
  cards.forEach(function (c) {
    var t = c.querySelector('.poly-component__title, .ui-search-item__title') || c.querySelector('h2, h3');
    if (!t) return;
    var a = t.closest('a') || t.querySelector('a') || c.querySelector('a[href]');
    // Current price: skips the crossed-out one and the installments
    var p = c.querySelector('.poly-price__current .andes-money-amount');
    if (!p) p = Array.prototype.find.call(c.querySelectorAll('.andes-money-amount'), function (m) {
      return !m.closest('s') && !/previous/.test(m.className) && !m.closest('[class*=installments]');
    });
    var f = p && p.querySelector('.andes-money-amount__fraction');
    var ce = p && p.querySelector('.andes-money-amount__cents');
    items.push({
      title: txt(t),
      whole: f ? txt(f).replace(/\D/g, '') : '',
      cents: ce ? txt(ce).replace(/\D/g, '') : '',
      currency: p ? txt(p.querySelector('.andes-money-amount__currency-symbol')) : '',
      link: a ? a.href : '',
      freeShipping: /env[ií]o gratis|llega gratis|frete gr[áa]tis|chegar[áa] gr[áa]tis/i.test(txt(c))
    });
  });
  // The "Next" button may come with an empty href: then the real addresses are in the page's data
  var next = '';
  var button = document.querySelector('.andes-pagination__button--next:not(.andes-pagination__button--disabled) a');
  if (button) {
    if (button.getAttribute('href')) next = button.href;
    else {
      var from = function (u) { var m = /_Desde_(\d+)/.exec(u); return m ? +m[1] : 1; };
      var here = from(location.href), best = Infinity;
      document.querySelectorAll('script').forEach(function (s) {
        var urls = s.textContent.replace(/\\u002F/gi, '/').replace(/\\\//g, '/')
          .match(/https:\/\/lista(?:do)?\.mercadoli[bv]re\.[a-z.]+\/[^"'\\\s<>]*_Desde_\d+[^"'\\\s<>]*/g) || [];
        urls.forEach(function (u) { var d = from(u); if (d > here && d < best && new URL(u).host === location.host) { best = d; next = u; } });
      });
    }
  }
  return {
    items: items,
    next: next,
    empty: /no hay publicaciones que coincidan|n[ãa]o h[áa] an[úu]ncios que correspondam/i.test(document.body ? document.body.innerText : '')
  };
})()
