// Мини-скрипт интерфейса (без библиотек): бургер-меню, уведомления, вкладки профиля,
// тёмная тема, меню пользователя, поиск пункта выдачи.
(function () {
    'use strict';

    var header = document.querySelector('.site-header');
    var toggle = document.querySelector('.nav-toggle');
    if (header && toggle) {
        toggle.addEventListener('click', function () {
            var open = header.classList.toggle('is-open');
            toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
    }

    document.querySelectorAll('.alert-close').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var alert = btn.closest('.alert');
            if (alert) { alert.remove(); }
        });
    });

    // Вкладки: <button class="tab" data-tab="id"> показывает <div data-panel="id">
    document.querySelectorAll('[data-tabs]').forEach(function (box) {
        var tabs = box.querySelectorAll('.tab');
        function show(tab) {
            tabs.forEach(function (t) { t.classList.toggle('active', t === tab); });
            box.querySelectorAll('[data-panel]').forEach(function (p) {
                p.classList.toggle('hidden', p.dataset.panel !== tab.dataset.tab);
            });
        }
        tabs.forEach(function (tab) {
            tab.addEventListener('click', function () {
                show(tab);
                if (history.replaceState) { history.replaceState(null, '', '#' + tab.dataset.tab); }
            });
        });
        var start = box.querySelector('.tab[data-tab="' + location.hash.slice(1) + '"]');
        if (start) { show(start); box.scrollIntoView(); } else if (tabs[0]) { show(tabs[0]); }
    });
    // Тёмная тема. Класс theme-anim включает плавный переход цветов только на время переключения.
    var root = document.documentElement;
    var themeBtn = document.querySelector('.theme-toggle');
    function syncThemeButton() {
        if (themeBtn) { themeBtn.setAttribute('aria-pressed', root.getAttribute('data-theme') === 'dark' ? 'true' : 'false'); }
    }
    syncThemeButton();
    if (themeBtn) {
        themeBtn.addEventListener('click', function () {
            var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            root.classList.add('theme-anim');
            root.setAttribute('data-theme', next);
            try { localStorage.setItem('theme', next); } catch (e) {}
            syncThemeButton();
            window.setTimeout(function () { root.classList.remove('theme-anim'); }, 500);
        });
    }

    // Меню пользователя: на компьютере открывается наведением (CSS), на телефоне нажатием.
    var userMenu = document.querySelector('.user-menu');
    if (userMenu) {
        var trigger = userMenu.querySelector('.user-trigger');
        function setOpen(open) {
            userMenu.classList.toggle('is-open', open);
            trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
        }
        trigger.addEventListener('click', function () { setOpen(!userMenu.classList.contains('is-open')); });
        document.addEventListener('click', function (e) { if (!userMenu.contains(e.target)) { setOpen(false); } });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { setOpen(false); } });
    }

    // Пункты выдачи: фильтр списка по улице.
    var search = document.getElementById('pickupSearch');
    if (search) {
        var options = document.querySelectorAll('.pickup-option');
        var empty = document.querySelector('.pickup-empty');
        search.addEventListener('input', function () {
            var q = search.value.trim().toLowerCase();
            var shown = 0;
            options.forEach(function (o) {
                var hit = o.dataset.address.indexOf(q) !== -1;
                o.classList.toggle('hidden', !hit);
                if (hit) { shown++; }
            });
            if (empty) { empty.classList.toggle('hidden', shown > 0); }
        });
    }
})();
