// Галерея: плавное появление при прокрутке и просмотр на весь экран
// (стрелки, Esc, свайп на телефоне, соседние фото подгружаются заранее).
(() => {
    const items = document.querySelectorAll('.fade-in-viewport');
    if ('IntersectionObserver' in window) {
        const io = new IntersectionObserver((entries) => {
            for (const e of entries) {
                if (e.isIntersecting) { e.target.classList.add('visible'); io.unobserve(e.target); }
            }
        }, { rootMargin: '200px 0px', threshold: 0.01 });
        items.forEach((el) => io.observe(el));
    } else {
        items.forEach((el) => el.classList.add('visible'));
    }

    const images = Array.from(document.querySelectorAll('.clickable-image'));
    const overlay = document.getElementById('overlay');
    const large = document.getElementById('large-image');
    let current = 0;

    const fullSrc = (i) => images[i].dataset.full || images[i].currentSrc || images[i].src;
    const preload = (i) => { const im = new Image(); im.src = fullSrc((i + images.length) % images.length); };

    function show(i) {
        current = (i + images.length) % images.length;
        large.src = images[current].currentSrc || images[current].src;   // уже загруженная превью — мгновенно
        const full = new Image();
        full.onload = () => { if (fullSrc(current) === full.src || full.src.endsWith(fullSrc(current))) large.src = full.src; };
        full.src = fullSrc(current);
        large.alt = images[current].alt;
        overlay.classList.add('open');
        overlay.setAttribute('aria-hidden', 'false');
        preload(current + 1);
        preload(current - 1);
    }

    function close() {
        overlay.classList.remove('open');
        overlay.setAttribute('aria-hidden', 'true');
    }

    images.forEach((img, i) => img.addEventListener('click', () => show(i)));
    overlay.querySelector('.left-arrow').addEventListener('click', (e) => { e.stopPropagation(); show(current - 1); });
    overlay.querySelector('.right-arrow').addEventListener('click', (e) => { e.stopPropagation(); show(current + 1); });
    overlay.querySelector('.close-button').addEventListener('click', close);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

    document.addEventListener('keydown', (e) => {
        if (!overlay.classList.contains('open')) return;
        if (e.key === 'Escape') close();
        if (e.key === 'ArrowLeft') show(current - 1);
        if (e.key === 'ArrowRight') show(current + 1);
    });

    let x0 = null;
    overlay.addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; }, { passive: true });
    overlay.addEventListener('touchend', (e) => {
        if (x0 === null) return;
        const dx = e.changedTouches[0].clientX - x0;
        if (Math.abs(dx) > 50) show(current + (dx < 0 ? 1 : -1));
        x0 = null;
    });
})();
