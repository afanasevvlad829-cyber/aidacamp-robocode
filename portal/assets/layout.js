// Подгружает общую шапку и футер на каждой странице
(function() {
  // Подгружаем icons.css если не подгружен
  if (!document.querySelector('link[href*="icons.css"]')) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/docs/assets/icons.css';
    document.head.appendChild(link);
  }

  const ACTIVE = document.body.dataset.active || '';

  // Lucide-иконки (SVG-набор как у Vercel/shadcn)
  const ICONS = {
    welcome:   '<path d="M3 12l2-2 7 7L22 7l-2-2-9 9-5-5z"/>',
    student:   '<path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/>',
    teacher:   '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 9h6M9 13h6M9 17h3"/>',
    admin:     '<path d="M12 2l3 7h7l-5.5 4.5L18 21l-6-4-6 4 1.5-7.5L2 9h7z"/>',
    scenarios: '<path d="M2 3h20v18H2z"/><path d="M2 9h20M9 3v18"/>',
    bots:      '<rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><path d="M8 16h.01M16 16h.01"/>',
    train:     '<path d="M12 2v6"/><circle cx="12" cy="14" r="6"/><path d="M9 14h6M12 11v6"/>',
    tour:      '<polygon points="6 3 20 12 6 21 6 3"/>',
    handbook:  '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2zM22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    catalog:   '<path d="M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z"/>',
    dashboard: '<path d="M3 3h8v10H3zM13 3h8v6h-8zM13 11h8v10h-8zM3 15h8v6H3z"/>',
    studio:    '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    external:  '<path d="M7 17l10-10M7 7h10v10"/>',
  };
  function icon(name, size = 16) {
    const path = ICONS[name] || '';
    return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0">${path}</svg>`;
  }

  const navItems = [
    ['/docs/welcome.html',   'Старт',          'welcome'],
    ['/docs/student.html',   'Ученик',         'student'],
    ['/docs/teacher.html',   'Преподаватель',  'teacher'],
    ['/docs/handbook.html',  'Методичка',      'handbook'],
    ['/docs/admin.html',     'Админ',          'admin'],
    ['/docs/scenarios.html', 'Сценарии',       'scenarios'],
    ['/docs/bots.html',      'Боты',           'bots'],
    ['/docs/train.html',     'Нейросети',      'train'],
    ['/docs/catalog.html',   'Каталог',        'catalog'],
    ['/docs/quests.html',    'AI-квесты',      'quests'],
    ['/docs/dashboard.html', 'Кабинет',        'dashboard'],
    ['/docs/tour.html',      'Тур',            'tour'],
  ];

  const header = document.createElement('header');
  header.className = 'topbar';
  header.innerHTML = `
    <div class="topbar-inner">
      <a class="brand" href="/docs/">
        <span class="brand-logo">АК</span>
        <span class="brand-name">AI-студия</span>
      </a>
      <nav class="nav">
        ${navItems.map(([href, label, key]) =>
          `<a href="${href}" class="${key === ACTIVE ? 'active' : ''}">${icon(key)}<span style="margin-left:6px">${label}</span></a>`
        ).join('')}
        <a href="/" style="color: var(--orange); font-weight: 500;">${icon('external')}<span style="margin-left:6px">студия</span></a>
      </nav>
      <div class="account" id="aidaAccount">
        <button class="account-btn" type="button" aria-haspopup="true" aria-expanded="false">
          <span class="account-avatar" id="aidaAccAvatar">?</span>
          <span class="account-name" id="aidaAccName">аккаунт</span>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;opacity:.7;"><path d="M6 9l6 6 6-6"/></svg>
        </button>
        <div class="account-menu" role="menu">
          <div class="account-head">
            <div class="account-name-full" id="aidaAccNameFull">—</div>
            <div class="account-email" id="aidaAccEmail">—</div>
            <div class="account-role" id="aidaAccRole">—</div>
          </div>
          <a href="/" role="menuitem">${icon('studio')}<span>студия</span></a>
          <a href="/?settings=open" role="menuitem">${icon('admin')}<span>профиль и настройки</span></a>
          <a href="#" role="menuitem" id="aidaAccLogout">${icon('external')}<span>выйти</span></a>
        </div>
      </div>
    </div>`;
  document.body.insertBefore(header, document.body.firstChild);
  initAccount();

  const footer = document.createElement('footer');
  footer.innerHTML = `
    <div class="container" style="padding: var(--space-6) var(--space-6);">
      <p>AI-студия АйДаКемп · документация v1.1 ·
         <a href="/">открыть студию</a> ·
         <a href="https://aidacamp.ru">сайт лагеря</a></p>
    </div>`;
  document.body.appendChild(footer);

  // === Аккаунт ===
  async function initAccount() {
    const btn  = document.querySelector('#aidaAccount .account-btn');
    const menu = document.querySelector('#aidaAccount .account-menu');
    if (!btn || !menu) return;
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const open = menu.classList.toggle('open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.addEventListener('click', e => {
      if (!document.getElementById('aidaAccount').contains(e.target)) {
        menu.classList.remove('open');
        btn.setAttribute('aria-expanded','false');
      }
    });
    document.getElementById('aidaAccLogout').addEventListener('click', async (e) => {
      e.preventDefault();
      try { await fetch('/api/v1/auths/signout', { method: 'GET', credentials: 'include' }); } catch(_){}
      try { localStorage.removeItem('token'); } catch(_){}
      location.href = '/auth';
    });
    // Подгрузим инфу о юзере
    try {
      const r = await fetch('/api/v1/auths/', { credentials: 'include' });
      if (!r.ok) { showAnon(); return; }
      const u = await r.json();
      const name = u.name || 'аккаунт';
      const initials = (name || '?').trim().split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase() || '?';
      document.getElementById('aidaAccAvatar').textContent = initials;
      document.getElementById('aidaAccName').textContent   = name;
      document.getElementById('aidaAccNameFull').textContent = name;
      document.getElementById('aidaAccEmail').textContent = u.email || '';
      const roleMap = { admin: 'администратор', user: 'преподаватель', pending: 'ожидает подтверждения' };
      document.getElementById('aidaAccRole').textContent = roleMap[u.role] || u.role || '';
    } catch(_) { showAnon(); }
    function showAnon() {
      document.getElementById('aidaAccAvatar').textContent = '↩';
      document.getElementById('aidaAccName').textContent = 'войти';
      document.getElementById('aidaAccNameFull').textContent = 'Не авторизован';
      document.getElementById('aidaAccEmail').textContent = '';
      document.getElementById('aidaAccRole').textContent  = '';
      document.getElementById('aidaAccLogout').textContent = 'войти в студию';
      document.getElementById('aidaAccLogout').onclick = (e) => { e.preventDefault(); location.href='/auth'; };
    }
  }
})();
