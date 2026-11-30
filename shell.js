// Shared by every signed-in page: navigation, sign-in check, name display, menu, pop-ups, logout.

// ---------- 1. Sign-in check ----------
const isAdminSession = () => localStorage.getItem('user_role') === 'admin';

function logout() {
    // Administrators have their own landing page and login page.
    confirmLogout(() => signOut(isAdminSession() ? 'admin_landing.html' : 'landing.html'));
}
let signingOut = false;
async function signOut(nextPage = isAdminSession() ? 'admin_login.html' : 'login.html') {
    if (signingOut) return; // a second call must not change where the first one is going
    signingOut = true;
    const token = localStorage.getItem('token');
    localStorage.removeItem('token');
    localStorage.removeItem('user_role');
    localStorage.removeItem('username');
    localStorage.removeItem('associated_id');
    sessionStorage.clear();
    if (token) {
        // Cancel the login on the server too. Waits at most 3 seconds.
        const giveUp = new AbortController();
        const timer = setTimeout(() => giveUp.abort(), 3000);
        try {
            await fetch('http://localhost:8000/api/logout', {
                method: 'POST', headers: { Authorization: `Bearer ${token}` },
                keepalive: true, signal: giveUp.signal
            });
        } catch { /* server not reachable: still sign out on this computer */ }
        clearTimeout(timer);
    }
    window.location.href = nextPage;
}
if (!localStorage.getItem('token') || localStorage.getItem('user_role') !== PAGE_ROLE) signOut();

// Styled confirmation pop-up (uses the .confirm-dialog styles in design.css).
function confirmLogout(onYes) {
    let box = document.getElementById('app-confirm');
    if (!box) {
        box = document.createElement('dialog');
        box.id = 'app-confirm';
        box.className = 'confirm-dialog';
        box.setAttribute('aria-labelledby', 'app-confirm-title');
        box.innerHTML = '<h2 id="app-confirm-title">Log out of SKILLSYNC?</h2>'
            + '<p>You will need to sign in again to continue.</p>'
            + '<div class="confirm-dialog-actions">'
            + '<button type="button" class="button button-secondary" data-confirm-cancel>Cancel</button>'
            + '<button type="button" class="button button-danger" data-confirm-ok>Yes, log out</button></div>';
        document.body.append(box);
        box.querySelector('[data-confirm-cancel]').addEventListener('click', () => box.close());
        box.addEventListener('click', e => { if (e.target === box) box.close(); });
    }
    box.querySelector('[data-confirm-ok]').onclick = onYes;
    box.showModal();
    box.querySelector('[data-confirm-cancel]').focus();
}

// ---------- 2. Navigation menu (edit your links here) ----------
// An item without "href" has no feature yet. It shows as "Soon" and cannot be clicked.
// When you build that page, add  href: 'your-page.html'  to the item.
// "also" lists other pages that should keep the same item highlighted.
const SHOW_COMING_SOON = true; // set to false to hide unfinished items

const NAVIGATION = {
    student: {
        label: 'Student', home: 'student_dashboard.html',
        primary: [
            { label: 'Research Proposals', icon: 'document', href: 'index.html', also: ['adviser-breakdown.html'] },
            { label: 'Adviser Requests', icon: 'inbox', href: 'requests.html' },
            { label: 'Adviser Assignments', icon: 'clipboard-check', href: 'assignments.html' },
        ],
        groupTitle: 'Profile',
        secondary: [{ label: 'Student Profile', icon: 'user', href: 'profile.html' }],
        account: [{ label: 'Profile', href: 'profile.html' }, { label: 'Settings', href: 'account_settings.html' }],
    },
    teacher: {
        label: 'Adviser', home: 'teacher_dashboard.html',
        primary: [
            { label: 'Adviser Requests', icon: 'inbox', href: 'requests.html' },
            { label: 'Assigned Students', icon: 'graduation-cap', href: 'assignments.html' },
        ],
        groupTitle: 'Profile & Skills',
        secondary: [
            { label: 'Adviser Profile', icon: 'user', href: 'profile.html' },
            { label: 'Adviser Skills', icon: 'sparkles', href: 'adviser_skills.html' },
        ],
        account: [{ label: 'Profile', href: 'profile.html' }, { label: 'Settings', href: 'account_settings.html' }],
    },
    admin: {
        label: 'Admin', home: 'admin_dashboard.html',
        primary: [
            { label: 'Research Proposals', icon: 'document', href: 'proposals.html' },
            { label: 'Adviser Requests', icon: 'inbox', href: 'requests.html' },
            { label: 'Adviser Assignments', icon: 'clipboard-check', href: 'assignments.html' },
            { label: 'History', icon: 'clock', href: 'history.html' },
        ],
        groupTitle: 'Management',
        secondary: [
            { label: 'Accounts', icon: 'users', href: 'accounts.html' },
            { label: 'Adviser Skills', icon: 'sparkles', href: 'admin_adviser_skills.html' },
            { label: 'Advisory Limits', icon: 'sliders', href: 'advisory_limits.html' },
        ],
        account: [{ label: 'Settings', href: 'account_settings.html' }],
    },
};

// Icon paths inspired by Lucide (ISC License).
const ICONS = {
    'dashboard': '<rect x="3" y="3" width="8" height="8" rx="1" /><rect x="13" y="3" width="8" height="5" rx="1" /><rect x="13" y="10" width="8" height="11" rx="1" /><rect x="3" y="13" width="8" height="8" rx="1" />',
    'document': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M8 13h8M8 17h8" />',
    'inbox': '<path d="M4 4h16l2 11v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4z" /><path d="M2 15h6l2 3h4l2-3h6" />',
    'clipboard-check': '<rect x="4" y="4" width="16" height="18" rx="2" /><path d="M9 4.5h6a1.5 1.5 0 0 0-1.5-1.5h-3A1.5 1.5 0 0 0 9 4.5zM8 13l2.5 2.5L16 10" />',
    'graduation-cap': '<path d="m2 10 10-5 10 5-10 5zM6 12v5c3.5 3 8.5 3 12 0v-5M22 10v6" />',
    'user': '<circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" />',
    'sparkles': '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 14l1.2 2.8L23 18l-2.8 1.2L19 22l-1.2-2.8L15 18l2.8-1.2zM5 2l.8 2.2L8 5l-2.2.8L5 8l-.8-2.2L2 5l2.2-.8z" />',
    'users': '<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />',
    'sliders': '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" />',
    'clock': '<circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />',
    'cog': '<path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.7a8 8 0 0 1-1.4.8l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.4-.8l-1.7.7-1.4-2.4 1.4-1.1a7 7 0 0 1 0-1.6l-1.4-1.1 1.4-2.4 1.7.7a8 8 0 0 1 1.4-.8l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.4.8l1.7-.7 1.4 2.4-1.4 1.1a7 7 0 0 1 0 1.6z" transform="translate(-1 -2)" />',
    'logout': '<path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />',
};

const currentPage = () => window.location.pathname.split('/').pop();

function iconSvg(name) {
    return '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.75" '
        + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + '</svg>';
}

function navItem(item) {
    if (!item.href) {
        if (!SHOW_COMING_SOON) return '';
        return `<span class="nav-item nav-soon" aria-disabled="true">${iconSvg(item.icon)}`
            + `<span class="nav-label">${item.label}</span><span class="nav-tag">Soon</span></span>`;
    }
    const also = (item.also || []).join(' ');
    return `<a href="${item.href}" class="nav-item" data-also="${also}">${iconSvg(item.icon)}`
        + `<span class="nav-label">${item.label}</span></a>`;
}

function markActiveLink() {
    document.querySelectorAll('.sidebar a.nav-item').forEach(link => {
        const [page, hash = ''] = link.getAttribute('href').split('#');
        let active = page === currentPage() || link.dataset.also.split(' ').includes(currentPage());
        // Accounts and Advisory Limits are two tabs of the same page.
        if (active && page === 'accounts.html') active = (hash === 'teacher') === (window.location.hash === '#teacher');
        link.classList.toggle('active', active);
        if (active) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
    });
}

function buildNavigation(role) {
    const menu = NAVIGATION[role];
    if (!menu) return;

    document.querySelector('.sidebar-brand').href = menu.home;
    document.querySelector('.sidebar-caption').textContent = `${menu.label} Workspace`;

    const dashboard = { label: 'Dashboard', icon: 'dashboard', href: menu.home };
    const secondary = menu.secondary.map(navItem).join('');
    document.querySelector('.sidebar-navigation').innerHTML =
        `<div class="nav-group">${[dashboard, ...menu.primary].map(navItem).join('')}</div>`
        + (secondary ? `<div class="nav-group"><p class="nav-group-label">${menu.groupTitle}</p>${secondary}</div>` : '')
        + '<div class="nav-group nav-account">'
        + navItem({ label: 'Account Settings', icon: 'cog', href: 'account_settings.html' })
        + `<button type="button" class="nav-item nav-logout" data-logout>${iconSvg('logout')}`
        + '<span class="nav-label">Logout</span></button></div>';

    // Account menu at the top right: keep the name header, rebuild the links under it.
    const panel = document.querySelector('.account-panel');
    const header = panel.querySelector('.account-panel-header');
    panel.replaceChildren(header);
    panel.insertAdjacentHTML('beforeend', menu.account
        .filter(item => item.href || SHOW_COMING_SOON)
        .map(item => item.href
            ? `<a href="${item.href}">${item.label}</a>`
            : `<span class="menu-soon" aria-disabled="true">${item.label}<span class="nav-tag">Soon</span></span>`)
        .join('') + '<button type="button" data-logout>Logout</button>');

    markActiveLink();
}
buildNavigation(PAGE_ROLE);
window.addEventListener('hashchange', markActiveLink);

// Keep the address and the highlighted item in step with the tabs on accounts.html.
[['tabStudent', ''], ['tabTeacher', '#teacher']].forEach(([id, hash]) => {
    document.getElementById(id)?.addEventListener('click', () => {
        window.history.replaceState(null, '', window.location.pathname + hash);
        markActiveLink();
    });
});

// Dashboard stat tiles that now have a page to open.
document.querySelectorAll('.dash-tile dt a').forEach(link => {
    const label = link.textContent.trim();
    if (PAGE_ROLE === 'student' && label === 'Research Proposals') link.href = 'index.html';
    if (PAGE_ROLE === 'teacher' && label === 'Advisory Load') link.href = 'assignments.html';
});

// ---------- 3. Name, pop-ups, and buttons ----------
function showName(name) {
    const words = name.replace(/^(Prof|Dr|Engr|Mr|Ms|Mrs)\.?\s+/i, '').split(/\s+/).filter(Boolean);
    const initials = (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0, 2)).toUpperCase();
    document.querySelectorAll('.user-avatar-initials').forEach(e => e.textContent = initials);
    document.querySelector('.hero-name').textContent = name + '!';
    document.querySelector('.account-name').textContent = name;
    document.querySelector('.account-panel-header p').textContent = name;
}
showName(localStorage.getItem('username') || 'User');

// Shows the profile photo inside every avatar. Without a photo the initials stay.
// Pages call refreshAvatar() after the photo changes.
let avatarUrl = null;
async function refreshAvatar() {
    const token = localStorage.getItem('token');
    if (!token) return;
    try {
        const response = await fetch('http://localhost:8000/api/account/photo', {
            headers: { Authorization: `Bearer ${token}` }, cache: 'no-cache'
        });
        document.querySelectorAll('.user-avatar-photo').forEach(img => img.remove());
        if (avatarUrl) { URL.revokeObjectURL(avatarUrl); avatarUrl = null; }
        if (response.status !== 200) return; // 204 = no photo yet
        avatarUrl = URL.createObjectURL(await response.blob());
        document.querySelectorAll('.user-avatar').forEach(avatar => {
            const img = document.createElement('img');
            img.className = 'user-avatar-photo';
            img.alt = '';
            img.src = avatarUrl;
            avatar.prepend(img);
        });
    } catch { /* the initials stay: the page works without the photo */ }
}
refreshAvatar();

document.querySelectorAll('[data-logout]').forEach(b => b.addEventListener('click', logout));
// Links without a feature behind them stay on the page.
document.addEventListener('click', e => { if (e.target.closest('a[href="#"]')) e.preventDefault(); });
document.querySelectorAll('[data-open-modal]').forEach(b => b.addEventListener('click', () => {
    if (typeof closeMobileSidebar === 'function') closeMobileSidebar(false);
    document.getElementById(b.dataset.openModal)?.showModal();
}));
document.querySelectorAll('[data-close-modal]').forEach(b => b.addEventListener('click', () => b.closest('dialog')?.close()));
document.querySelectorAll('dialog.list-modal').forEach(d => d.addEventListener('click', e => { if (e.target === d) d.close(); }));

// ---------- 4. Sidebar: collapse on desktop, slide-in menu on phones ----------
const sidebar = document.getElementById('workspace-sidebar');
const menuButton = document.querySelector('[data-sidebar-toggle]');
const overlay = document.querySelector('[data-sidebar-overlay]');
const appMain = document.querySelector('.app-main');
const mobileViewport = window.matchMedia('(max-width: 900px)');
const sidebarToggleLabel = menuButton?.querySelector('[data-sidebar-toggle-label]');
// Desktop collapse/expand button, inside the sidebar above Dashboard.
const collapseButton = document.querySelector('[data-sidebar-collapse]');
const sidebarPreferenceKey = 'skillsync.sidebar';

function readSidebarPreference() {
    try {
        return window.localStorage.getItem(sidebarPreferenceKey) === 'collapsed' ? 'collapsed' : 'expanded';
    } catch {
        return 'expanded';
    }
}

function writeSidebarPreference(preference) {
    try {
        window.localStorage.setItem(sidebarPreferenceKey, preference);
    } catch {
        // The visible state still works when storage is unavailable.
    }
}

function updateDesktopSidebarToggle() {
    const collapsed = document.documentElement.classList.contains('sidebar-collapsed');
    if (collapseButton) collapseButton.setAttribute('aria-expanded', String(!collapsed));
    if (collapseButton) {
        const text = collapsed ? 'Expand menu' : 'Collapse menu';
        collapseButton.setAttribute('aria-label', text);
        collapseButton.setAttribute('title', text);
    }
    updateSidebarTitles(collapsed);
}

function updateSidebarTitles(collapsed) {
    if (!sidebar) return;

    sidebar.querySelectorAll('.nav-item').forEach((item) => {
        const label = item.querySelector('.nav-label')?.textContent.trim();
        if (collapsed && label) {
            item.title = label;
        } else {
            item.removeAttribute('title');
        }
    });
}

function syncSidebarState() {
    if (!sidebar || !menuButton) return;

    if (mobileViewport.matches) {
        menuButton.setAttribute('aria-expanded', String(sidebar.classList.contains('is-open')));
        if (sidebarToggleLabel) sidebarToggleLabel.textContent = 'Menu';
        updateSidebarTitles(false);
        return;
    }

    const collapsed = readSidebarPreference() === 'collapsed';
    document.documentElement.classList.toggle('sidebar-collapsed', collapsed);
    updateDesktopSidebarToggle();
}

function closeDropdowns(except = null) {
    document.querySelectorAll('[data-dropdown][open]').forEach((dropdown) => {
        if (dropdown !== except) dropdown.open = false;
    });
}

function closeMobileSidebar(restoreFocus = true) {
    if (!sidebar || !menuButton) return;
    const wasOpen = sidebar.classList.contains('is-open');
    sidebar.classList.remove('is-open');
    document.body.classList.remove('sidebar-open');
    if (mobileViewport.matches) menuButton.setAttribute('aria-expanded', 'false');
    overlay.hidden = true;
    appMain.inert = false;
    if (wasOpen && restoreFocus) menuButton.focus();
    if (mobileViewport.matches) syncSidebarState();
}

collapseButton?.addEventListener('click', () => {
    if (mobileViewport.matches) return;
    const collapsed = !document.documentElement.classList.contains('sidebar-collapsed');
    document.documentElement.classList.toggle('sidebar-collapsed', collapsed);
    writeSidebarPreference(collapsed ? 'collapsed' : 'expanded');
    updateDesktopSidebarToggle();
    collapseButton.focus();
});

menuButton?.addEventListener('click', () => {
    if (!mobileViewport.matches) return; // desktop uses the collapse button inside the sidebar

    if (sidebar.classList.contains('is-open')) {
        closeMobileSidebar();
        return;
    }
    closeDropdowns();
    sidebar.classList.add('is-open');
    document.body.classList.add('sidebar-open');
    menuButton.setAttribute('aria-expanded', 'true');
    if (sidebarToggleLabel) sidebarToggleLabel.textContent = 'Menu';
    overlay.hidden = false;
    appMain.inert = true;
    sidebar.querySelector('[data-sidebar-close]').focus();
});

overlay?.addEventListener('click', () => closeMobileSidebar());
document.querySelector('[data-sidebar-close]')?.addEventListener('click', () => closeMobileSidebar());
mobileViewport.addEventListener('change', () => {
    closeMobileSidebar(false);
    syncSidebarState();
});
window.addEventListener('pageshow', () => {
    closeMobileSidebar(false);
    syncSidebarState();
});
syncSidebarState();

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
        if (mobileViewport.matches) closeMobileSidebar();
        const dropdown = document.querySelector('[data-dropdown][open]');
        dropdown?.querySelector('summary')?.focus();
        closeDropdowns();
    }
    if (event.key === 'Tab' && sidebar?.classList.contains('is-open')) {
        const controls = [...sidebar.querySelectorAll('a[href], button:not([disabled])')];
        const first = controls[0];
        const last = controls.at(-1);
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    }
});

document.addEventListener('click', (event) => {
    closeDropdowns(event.target.closest('[data-dropdown]'));
    if (event.target.closest('.sidebar a, [data-dropdown] a')) {
        closeDropdowns();
        if (mobileViewport.matches) closeMobileSidebar();
    }
});
document.addEventListener('focusin', (event) => {
    closeDropdowns(event.target.closest('[data-dropdown]'));
});

