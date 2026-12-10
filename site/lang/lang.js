/* LearnOpenGL local bilingual layer
 * Modes: en / cn / bi (persisted in localStorage)
 * - click a paragraph to flip that single block between EN and CN
 * - select text -> floating popup with speech + translate (shows the
 *   other-language text of the block containing the selection)
 */
(function () {
  'use strict';

  var MODE_KEY = 'lo_lang_mode';
  var mode = 'en';
  try { mode = localStorage.getItem(MODE_KEY) || 'en'; } catch (e) { /* ignore */ }
  if (['en', 'cn', 'bi'].indexOf(mode) < 0) mode = 'en';

  var blocks = [];      // {el, key, en, cn, cur, cnEl}
  var navData = null;

  // site root (with trailing slash), taken from this script's own URL
  // (<root>/lang/lang.js): works both at a domain root and under a sub-path
  // such as /LearningOpenGL/ where GitHub Pages serves the site
  var BASE = '/';
  try {
    var self = document.currentScript || qs('script[src*="lang.js"]');
    if (self) BASE = new URL('../', self.src).pathname;
  } catch (e) { /* ignore */ }

  function qs(sel, root) { return (root || document).querySelector(sel); }
  function qsa(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function closest(el, sel) { return el && el.closest ? el.closest(sel) : null; }

  function getPageId() {
    var u = qs('#content-url');
    if (u && u.textContent.trim()) return u.textContent.trim();
    var p = location.pathname;
    if (p.indexOf(BASE) === 0) p = p.slice(BASE.length);
    return p.replace(/^\/+|\/+$/g, '');
  }

  /* ---------------------------------------------------------------- init */
  function init() {
    var pageId = getPageId();
    qsa('#content [data-blk]').forEach(function (el) {
      blocks.push({ el: el, key: el.getAttribute('data-blk'), en: el.innerHTML, cn: null, cur: 'en', cnEl: null });
    });
    loadJson(BASE + 'lang/translations/' + encodeURIComponent(pageId.replace(/\//g, '++')) + '.json', function (t) {
      t = (t && t.blocks) || {};
      blocks.forEach(function (rec) {
        if (t[rec.key]) rec.cn = t[rec.key];
        rec.el.classList.toggle('lo-has-cn', !!rec.cn);
      });
      applyAll();
    });
    loadJson(BASE + 'lang/nav-cn.json', function (d) { navData = d || {}; applyNav(); });
    buildSwitcher();
    wireSelection();
    wireClicks();
  }

  function loadJson(url, cb) {
    try {
      fetch(url).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { cb(d); })['catch'](function () { cb(null); });
    } catch (e) { cb(null); }
  }

  function byEl(el) {
    for (var i = 0; i < blocks.length; i++) if (blocks[i].el === el) return blocks[i];
    return null;
  }

  /* ---------------------------------------------------------------- modes */
  function defaultLang() { return mode === 'cn' ? 'cn' : 'en'; }

  function removeSib(rec) {
    if (rec.cnEl && rec.cnEl.parentNode) rec.cnEl.parentNode.removeChild(rec.cnEl);
    rec.cnEl = null;
  }

  function applyBlock(rec) {
    var el = rec.el;
    if (mode === 'bi') {
      if (rec.cur !== 'en') { el.innerHTML = rec.en; rec.cur = 'en'; }
      if (rec.cn && !rec.cnEl) {
        var tag = el.tagName.toLowerCase();
        var sib = document.createElement((tag === 'note' || tag === 'warning') ? 'div' : tag);
        sib.className = 'lo-cn' + (tag === 'note' ? ' lo-cn-note' : '') + (tag === 'warning' ? ' lo-cn-warning' : '');
        sib.setAttribute('data-lo-cn', '1');
        sib.innerHTML = rec.cn;
        el.parentNode.insertBefore(sib, el.nextSibling);
        rec.cnEl = sib;
      }
      el.classList.remove('lo-swapped');
    } else {
      removeSib(rec);
      var want = (mode === 'cn' && rec.cn) ? 'cn' : 'en';
      if (rec.cur !== want) { el.innerHTML = want === 'cn' ? rec.cn : rec.en; rec.cur = want; }
      el.classList.toggle('lo-swapped', rec.cur !== defaultLang());
      el.classList.toggle('lo-no-cn', mode === 'cn' && !rec.cn);
    }
  }

  function applyAll() {
    blocks.forEach(applyBlock);
    typeset(qs('#content'));
    applyNav();
    updateSwitcher();
    try { localStorage.setItem(MODE_KEY, mode); } catch (e) { /* ignore */ }
  }

  function setMode(m) { mode = m; applyAll(); }

  function typeset(el) {
    if (window.MathJax && MathJax.Hub && MathJax.Hub.Queue) {
      try { MathJax.Hub.Queue(['Typeset', MathJax.Hub, el || null]); } catch (e) { /* ignore */ }
    }
  }

  /* ---------------------------------------------------------------- nav translation */
  function applyNav() {
    var nav = qs('#nav');
    if (!nav) return;
    if (!navData || mode === 'en') {
      qsa('[data-lo-orig]', nav).forEach(function (n) { n.textContent = n.getAttribute('data-lo-orig'); });
      return;
    }
    var sections = navData.sections || {};
    var pages = navData.pages || {};
    qsa('li', nav).forEach(function (li) {
      var id = li.getAttribute('id');
      if (id && sections[id]) {
        var sp = li.querySelector(':scope > span, :scope > a');
        if (sp) swapText(sp, sections[id]);
      }
    });
    var pre = BASE.slice(1);   // '' at a domain root, 'LearningOpenGL/' in a sub-path
    qsa('a[href^="/"]', nav).forEach(function (a) {
      var pid = a.getAttribute('href').slice(1);
      if (pre && pid.indexOf(pre) === 0) pid = pid.slice(pre.length);
      pid = pid.replace(/\/+$/, '');
      if (pid && pages[pid]) swapText(a, pages[pid]);
    });
    function swapText(node, cn) {
      if (!node.getAttribute('data-lo-orig')) node.setAttribute('data-lo-orig', node.textContent);
      node.textContent = cn + ' ';
    }
  }

  /* ---------------------------------------------------------------- switcher UI */
  var switcher = null;
  function buildSwitcher() {
    switcher = document.createElement('div');
    switcher.id = 'lo-switcher';
    switcher.innerHTML =
      '<button data-m="en">EN</button>' +
      '<button data-m="cn">中文</button>' +
      '<button data-m="bi">双语</button>' +
      '<span class="lo-help" title="说明">?</span>' +
      '<div class="lo-info">点击正文段落可单独切换该段语言；选中文字后可朗读或翻译。<br>' +
      '英文内容来自 learnopengl.com（CC BY-NC-SA 4.0，Joey de Vries），' +
      '中文翻译来自 LearnOpenGL-CN 社区项目，仅作个人学习使用。</div>';
    switcher.addEventListener('click', function (e) {
      var b = closest(e.target, 'button');
      if (b) { setMode(b.getAttribute('data-m')); return; }
      if (e.target.classList && e.target.classList.contains('lo-help')) {
        var info = switcher.querySelector('.lo-info');
        info.classList.toggle('show');
      }
    });
    document.body.appendChild(switcher);
    updateSwitcher();
  }
  function updateSwitcher() {
    if (!switcher) return;
    qsa('button', switcher).forEach(function (b) {
      b.classList.toggle('on', b.getAttribute('data-m') === mode);
    });
  }

  /* ---------------------------------------------------------------- click-to-flip */
  function wireClicks() {
    document.addEventListener('click', function (e) {
      var t = e.target;
      if (closest(t, '#lo-switcher, #lo-selpop, a, pre, code, img, video, button, input, textarea, table')) return;
      // a click right after selecting text is the end of a selection drag:
      // flipping the paragraph would destroy the selection (and the popup) -
      // only plain clicks (no active selection) toggle the language
      var sel = window.getSelection();
      if (sel && !sel.isCollapsed && String(sel).trim()) return;
      var sib = closest(t, '[data-lo-cn]');
      if (sib) { sib.classList.toggle('lo-sib-hidden'); return; }
      var el = closest(t, '[data-blk]');
      if (!el || !closest(el, '#content')) return;
      var rec = byEl(el);
      if (!rec) return;
      if (mode === 'bi') {
        if (rec.cnEl) rec.cnEl.classList.toggle('lo-sib-hidden');
        return;
      }
      if (!rec.cn) { flash(el); return; }
      rec.cur = rec.cur === 'en' ? 'cn' : 'en';
      el.innerHTML = rec.cur === 'cn' ? rec.cn : rec.en;
      el.classList.toggle('lo-swapped', rec.cur !== defaultLang());
      typeset(el);
    });
  }
  function flash(el) {
    el.classList.remove('lo-nocn-flash');
    void el.offsetWidth;
    el.classList.add('lo-nocn-flash');
  }

  /* ---------------------------------------------------------------- selection popup */
  var pop = null, popCtx = null;
  function ensurePop() {
    if (pop) return;
    pop = document.createElement('div');
    pop.id = 'lo-selpop';
    pop.innerHTML =
      '<div class="lo-pop-btns">' +
      '<button data-act="speak" title="朗读选中文字 / Speak selection">&#128266; 朗读</button>' +
      '<button data-act="trans" title="翻译（显示该段落的另一种语言）">&#35793; 翻译</button>' +
      '<button data-act="close" title="关闭">&#10005;</button>' +
      '</div><div class="lo-pop-body" style="display:none"></div>';
    pop.addEventListener('mousedown', function (e) { e.preventDefault(); }); // keep selection
    pop.addEventListener('click', function (e) {
      var b = closest(e.target, 'button');
      if (!b || !popCtx) return;
      var act = b.getAttribute('data-act');
      if (act === 'close') { hidePop(); return; }
      if (act === 'speak') { speak(popCtx.txt); return; }
      if (act === 'trans') { translate(popCtx.el, pop); }
    });
    document.body.appendChild(pop);
  }
  function hidePop() { if (pop) pop.style.display = 'none'; }

  function wireSelection() {
    document.addEventListener('mouseup', function (e) {
      if (pop && pop.contains(e.target)) return;
      setTimeout(function () { checkSelection(); }, 10);
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hidePop(); });
  }
  function checkSelection() {
    var sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) { hidePop(); return; }
    var txt = String(sel).trim();
    if (txt.length < 2) { hidePop(); return; }
    var node = sel.anchorNode;
    var el = node && (node.nodeType === 1 ? node : node.parentElement);
    var blk = el && closest(el, '[data-blk]');
    if (!blk || !closest(blk, '#content')) { hidePop(); return; }
    ensurePop();
    popCtx = { el: blk, txt: txt };
    var r = sel.getRangeAt(0).getBoundingClientRect();
    pop.querySelector('.lo-pop-body').style.display = 'none';
    pop.style.display = 'flex';
    var pw = pop.offsetWidth, ph = pop.offsetHeight;
    var x = Math.max(8, Math.min(window.innerWidth - pw - 8, r.left + r.width / 2 - pw / 2));
    var y = r.bottom + 10;
    if (y + ph > window.innerHeight - 8) y = Math.max(8, r.top - ph - 10);
    pop.style.left = x + 'px';
    pop.style.top = (window.scrollY + y) + 'px';
  }
  function speak(txt) {
    if (!('speechSynthesis' in window)) { alert('当前浏览器不支持语音合成'); return; }
    window.speechSynthesis.cancel();
    var u = new SpeechSynthesisUtterance(txt);
    u.lang = /[\u4e00-\u9fff]/.test(txt) ? 'zh-CN' : 'en-US';
    u.rate = 0.95;
    window.speechSynthesis.speak(u);
  }
  function translate(el, pop) {
    var rec = byEl(el);
    var body = pop.querySelector('.lo-pop-body');
    body.style.display = 'block';
    if (!rec) { body.textContent = '（该内容不支持翻译）'; return; }
    var fromCn = /[\u4e00-\u9fff]/.test(el.textContent);
    var other = fromCn ? rec.en : rec.cn;
    if (!other) { body.textContent = fromCn ? '该段落暂无英文原文缓存。' : '该段落暂无中文翻译。'; return; }
    var tmp = document.createElement('div');
    tmp.innerHTML = other;
    var label = fromCn ? '【EN】' : '【中】';
    body.textContent = label + tmp.textContent.replace(/\s+/g, ' ').trim();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
