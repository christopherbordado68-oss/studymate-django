/* Signed-in shell: one menu per role. On wide screens it is a sidebar card,
   on phones a bottom tab bar. Also adds the light/dark switch. */
(function () {
    var ICONS = {
        home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
        megaphone: '<path d="M3 11l18-5v12L3 14v-3z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
        calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
        check: '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
        note: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8"/>',
        user: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
        users: '<circle cx="9" cy="8" r="4"/><path d="M2 21v-1a7 7 0 0 1 14 0v1"/><path d="M16 4.5a4 4 0 0 1 0 7M22 21v-1a7 7 0 0 0-3-5.7"/>',
        badge: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
        grid: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M8 2v4M16 2v4M3 10h18M8 14h3M8 17h3M14 14h3M14 17h3"/>',
        logout: '<path d="M10 17l5-5-5-5M15 12H3"/><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/>',
        sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
        moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>'
    };

    var MENUS = {
        student: { label: 'Student menu', items: [
            { href: 'student-dashboard.html', text: 'Home', icon: 'home' },
            { href: 'announcements.html', text: 'News', long: 'Announcements', icon: 'megaphone' },
            { href: 'schedule.html', text: 'Schedule', icon: 'calendar' },
            { href: 'assignments.html', text: 'Tasks', long: 'Assignments', icon: 'check' },
            { href: 'notes.html', text: 'Notes', icon: 'note', also: ['add-note.html', 'note-saved.html'] },
            { href: 'profile.html', text: 'Profile', icon: 'user' }
        ] },
        instructor: { label: 'Instructor menu', items: [
            { href: 'instructor-dashboard.html', text: 'Home', icon: 'home' },
            { href: 'admin-assignments.html', text: 'Tasks', long: 'Assignments', icon: 'check', also: ['add-assignment.html', 'assignment-saved.html', 'admin-submissions.html'] },
            { href: 'admin-announcements.html', text: 'News', long: 'Announcements', icon: 'megaphone' },
            { href: 'admin-schedule.html', text: 'Schedule', icon: 'calendar' },
            { href: 'profile.html', text: 'Profile', icon: 'user' }
        ] },
        admin: { label: 'Admin menu', items: [
            { href: 'admin-dashboard.html', text: 'Home', icon: 'home' },
            { href: 'manage-accounts.html', text: 'Students', icon: 'users', also: ['add-student.html', 'add-student-success.html'] },
            { href: 'manage-instructors.html', text: 'Staff', long: 'Instructors', icon: 'badge', also: ['add-instructor.html'] },
            { href: 'manage-class-sections.html', text: 'Sections', long: 'Class sections', icon: 'grid' },
            { href: 'profile.html', text: 'Profile', icon: 'user' }
        ] }
    };

    var STAFF_PAGES = /^(admin-|instructor-|manage-|add-student|add-instructor|add-assignment|assignment-saved)/;

    function svg(name) {
        return '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + ICONS[name] + '</svg>';
    }

    var ROLE_LABELS = { student: 'Student', instructor: 'Instructor', admin: 'Administrator' };

    function storedUser() {
        try { return JSON.parse(localStorage.getItem('user') || sessionStorage.getItem('user') || 'null'); }
        catch (e) { return null; }
    }

    function escapeHtml(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
        });
    }

    function initials(name) {
        return String(name || '').trim().split(/\s+/).filter(Boolean).slice(0, 2)
            .map(function (w) { return w.charAt(0); }).join('').toUpperCase();
    }

    function displayName(user) {
        if (!user) return '';
        return (user.full_name || '').trim() || String(user.email || '').split('@')[0];
    }

    function fillAccountChip(chip, user, role) {
        var name = displayName(user) || ROLE_LABELS[role];
        chip.querySelector('.account-chip__avatar').textContent = initials(name) || ROLE_LABELS[role].charAt(0);
        chip.querySelector('strong').textContent = name;
        chip.title = name + ' · ' + ROLE_LABELS[role];
    }

    function currentRole(page) {
        var user = storedUser();
        if (user && MENUS[user.role]) return user.role;
        if (/^(admin-dashboard|manage-|add-student|add-instructor)/.test(page)) return 'admin';
        if (STAFF_PAGES.test(page)) return 'instructor';
        return 'student';
    }

    function setTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        try { localStorage.setItem('sm-theme', theme); } catch (e) { /* not saved, still applied */ }
        document.querySelectorAll('.theme-switch').forEach(function (btn) {
            var dark = theme === 'dark';
            btn.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
            btn.title = btn.getAttribute('aria-label');
            btn.innerHTML = svg(dark ? 'sun' : 'moon') + '<span>' + (dark ? 'Light mode' : 'Dark mode') + '</span>';
        });
    }

    function logOut(role) {
        ['token', 'user'].forEach(function (key) {
            localStorage.removeItem(key);
            sessionStorage.removeItem(key);
        });
        window.location.href = role === 'student' ? 'login.html' : 'admin-login.html';
    }

    function build() {
        var page = (location.pathname.split('/').pop() || 'student-dashboard.html').toLowerCase();
        var role = currentRole(page);
        var menu = MENUS[role];

        var nav = document.createElement('nav');
        nav.className = 'app-nav';
        nav.setAttribute('aria-label', menu.label);

        var links = menu.items.map(function (item) {
            var active = page === item.href || (item.also || []).indexOf(page) !== -1;
            return '<a class="app-nav__item' + (active ? ' is-active' : '') + '" href="' + item.href + '"' +
                (active ? ' aria-current="page"' : '') + '>' + svg(item.icon) +
                '<span class="app-nav__short">' + item.text + '</span>' +
                '<span class="app-nav__long">' + (item.long || item.text) + '</span></a>';
        }).join('');

        // Pages whose header already shows the account chip (the dashboards) don't repeat it here.
        var showChip = !document.querySelector('.account-chip');
        var onProfile = page === 'profile.html';
        var chip = showChip
            ? '<a class="account-chip app-nav__account" href="profile.html" aria-label="Open your profile"' + (onProfile ? ' aria-current="page"' : '') + '>' +
                  '<span class="account-chip__avatar" aria-hidden="true"></span>' +
                  '<span class="account-chip__copy"><strong></strong><small class="account-chip__role">' + escapeHtml(ROLE_LABELS[role]) + '</small></span>' +
                  '<svg class="account-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>' +
              '</a>'
            : '';

        nav.innerHTML =
            '<a class="app-nav__brand" href="' + menu.items[0].href + '">' +
                '<img src="logo.jpg" alt="">' +
                '<span><strong>Study Mate</strong><small>Colegio de Kidapawan</small></span></a>' +
            '<p class="app-nav__label">' + menu.label + '</p>' +
            '<div class="app-nav__links">' + links + '</div>' +
            '<div class="app-nav__foot">' + chip +
                '<button type="button" class="theme-switch app-nav__tool"></button>' +
                '<button type="button" class="app-nav__tool app-nav__logout">' + svg('logout') + '<span>Log out</span></button>' +
            '</div>';

        var fab = document.createElement('button');
        fab.type = 'button';
        fab.className = 'theme-switch theme-fab';

        document.body.classList.add('has-shell');
        document.body.prepend(nav);
        document.body.appendChild(fab);

        var chipEl = nav.querySelector('.app-nav__account');
        if (chipEl) {
            var user = storedUser();
            fillAccountChip(chipEl, user, role);
            // Older sign-ins may not have the name stored; ask the server once.
            var token = localStorage.getItem('token') || sessionStorage.getItem('token');
            if (!displayName(user) && token) {
                fetch('/api/me', { headers: { Authorization: 'Bearer ' + token } })
                    .then(function (res) { return res.ok ? res.json() : null; })
                    .then(function (data) { if (data && data.user) fillAccountChip(chipEl, data.user, role); })
                    .catch(function () { /* keep the role label */ });
            }
        }

        nav.querySelector('.app-nav__logout').addEventListener('click', function () { logOut(role); });
        document.querySelectorAll('.theme-switch').forEach(function (btn) {
            btn.addEventListener('click', function () {
                setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
            });
        });
        setTheme(document.documentElement.getAttribute('data-theme') || 'dark');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', build, { once: true });
    } else {
        build();
    }
})();
