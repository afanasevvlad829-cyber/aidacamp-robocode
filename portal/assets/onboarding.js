class Onboarding {
  constructor(steps, options = {}) {
    this.steps = steps;
    this.idx = 0;
    this.options = options;
    this.audio = new Audio();
    this.audio.preload = 'auto';
    this.audio.addEventListener('ended', () => {
      if (options.autoNext !== false) this.next();
      else this.stopWave();
    });
    this._build();
    this._initDrag();
  }

  _build() {
    this.overlay = document.createElement('div');
    this.overlay.className = 'onb-overlay';
    this.overlay.innerHTML = `
      <div class="onb-mask"></div>
      <div class="onb-spotlight"></div>
      <div class="onb-bubble">
        <div class="onb-drag-handle" title="перетащить">
          <span class="onb-step"></span>
          <span class="onb-grip">⋮⋮</span>
        </div>
        <div class="onb-audio-wave paused">
          <span></span><span></span><span></span><span></span><span></span><span></span><span></span>
        </div>
        <div class="onb-text"></div>
        <div class="onb-controls">
          <button class="icon prev" title="назад">←</button>
          <button class="icon pause" title="пауза">⏸</button>
          <div class="onb-progress"><div class="onb-progress-fill"></div></div>
          <button class="icon next" title="вперёд">→</button>
          <button class="primary finish" title="завершить">завершить</button>
          <button class="skip" title="пропустить">пропустить</button>
        </div>
      </div>
    `;
    document.body.appendChild(this.overlay);

    this.spotlight = this.overlay.querySelector('.onb-spotlight');
    this.bubble    = this.overlay.querySelector('.onb-bubble');
    this.text      = this.overlay.querySelector('.onb-text');
    this.numEl     = this.overlay.querySelector('.onb-step');
    this.fill      = this.overlay.querySelector('.onb-progress-fill');
    this.wave      = this.overlay.querySelector('.onb-audio-wave');
    this.handle    = this.overlay.querySelector('.onb-drag-handle');

    this.overlay.querySelector('.prev').onclick = () => this.prev();
    this.overlay.querySelector('.next').onclick = () => this.next();
    this.overlay.querySelector('.pause').onclick = () => this.togglePause();
    this.overlay.querySelector('.skip').onclick = () => this.close();
    this.overlay.querySelector('.finish').onclick = () => this.close();

    // Стартовая позиция bubble — снизу по центру
    this._setDefaultPosition();

    window.addEventListener('resize', () => this._reposition());

    this.show(0);
  }

  _setDefaultPosition() {
    // Восстановить из localStorage если есть
    try {
      const saved = JSON.parse(localStorage.getItem('onb_bubble_pos') || 'null');
      if (saved && saved.left != null && saved.top != null) {
        this.bubble.style.left = saved.left + 'px';
        this.bubble.style.top  = saved.top + 'px';
        this._userMoved = true;
        return;
      }
    } catch {}
    // По умолчанию — внизу по центру
    const W = window.innerWidth, H = window.innerHeight;
    const bw = 380, bh = 220;
    this.bubble.style.left = Math.round((W - bw) / 2) + 'px';
    this.bubble.style.top  = (H - bh - 24) + 'px';
    this._userMoved = false;
  }

  _initDrag() {
    let startX, startY, origLeft, origTop, dragging = false;
    this.handle.addEventListener('mousedown', e => {
      dragging = true;
      startX = e.clientX; startY = e.clientY;
      const r = this.bubble.getBoundingClientRect();
      origLeft = r.left; origTop = r.top;
      this.bubble.classList.add('dragging');
      e.preventDefault();
    });
    document.addEventListener('mousemove', e => {
      if (!dragging) return;
      const dx = e.clientX - startX, dy = e.clientY - startY;
      const W = window.innerWidth, H = window.innerHeight;
      const r = this.bubble.getBoundingClientRect();
      const newLeft = Math.max(8, Math.min(W - r.width - 8,  origLeft + dx));
      const newTop  = Math.max(8, Math.min(H - r.height - 8, origTop  + dy));
      this.bubble.style.left = newLeft + 'px';
      this.bubble.style.top  = newTop  + 'px';
      this._userMoved = true;
    });
    document.addEventListener('mouseup', () => {
      if (dragging) {
        dragging = false;
        this.bubble.classList.remove('dragging');
        // Сохраняем позицию
        const r = this.bubble.getBoundingClientRect();
        localStorage.setItem('onb_bubble_pos', JSON.stringify({ left: r.left, top: r.top }));
      }
    });
  }

  show(i) {
    if (i < 0 || i >= this.steps.length) return;
    this.idx = i;
    let s = this.steps[i];

    if (s.target && typeof s.target === 'function') {
      s = { ...s, target: s.target() };
    }

    this.numEl.textContent = `Шаг ${i + 1} / ${this.steps.length}`;
    this.text.textContent = s.text;
    this.fill.style.width = ((i + 1) / this.steps.length * 100) + '%';

    this.overlay.querySelector('.finish').style.display = i === this.steps.length - 1 ? 'inline-block' : 'none';
    this.overlay.querySelector('.next').style.display   = i === this.steps.length - 1 ? 'none' : 'inline-block';
    this.overlay.querySelector('.prev').disabled = i === 0;

    this._currentTarget = s.target;
    this._currentPad = s.pad || 8;

    this._updateSpotlight();

    if (s.audio) {
      this.audio.src = s.audio;
      const p = this.audio.play();
      if (p && p.catch) p.catch(() => {});
      this.wave.classList.remove('paused');
      this.overlay.querySelector('.pause').textContent = '⏸';
    } else {
      this.audio.pause();
      this.wave.classList.add('paused');
    }
  }

  _updateSpotlight() {
    const el = typeof this._currentTarget === 'string'
      ? document.querySelector(this._currentTarget)
      : this._currentTarget;
    if (!el) {
      this.spotlight.style.display = 'none';
      return;
    }
    const r = el.getBoundingClientRect();
    const pad = this._currentPad;
    Object.assign(this.spotlight.style, {
      display: 'block',
      top: (r.top - pad) + 'px',
      left: (r.left - pad) + 'px',
      width: (r.width + pad * 2) + 'px',
      height: (r.height + pad * 2) + 'px',
    });
  }

  _reposition() {
    this._updateSpotlight();
    // Bubble двигаем только если пользователь не перетаскивал
    if (!this._userMoved) this._setDefaultPosition();
  }

  next() { if (this.idx < this.steps.length - 1) this.show(this.idx + 1); }
  prev() { if (this.idx > 0) this.show(this.idx - 1); }
  togglePause() {
    if (this.audio.paused) {
      this.audio.play();
      this.wave.classList.remove('paused');
      this.overlay.querySelector('.pause').textContent = '⏸';
    } else {
      this.audio.pause();
      this.wave.classList.add('paused');
      this.overlay.querySelector('.pause').textContent = '▶';
    }
  }
  stopWave() { this.wave.classList.add('paused'); }
  close() {
    this.audio.pause();
    this.overlay.remove();
    if (this.options.onClose) this.options.onClose();
  }
}
window.Onboarding = Onboarding;
