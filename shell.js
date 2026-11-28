// Shared by every signed-in page: sign-in check, name display, menu, pop-ups, logout.
function logout() {
    if (!confirm('Are you sure you want to log out?')) return;
    signOut();
}
function signOut() {
    localStorage.removeItem('token');
    localStorage.removeItem('user_role');
    localStorage.removeItem('username');
    localStorage.removeItem('associated_id');
    sessionStorage.clear();
    window.location.href = 'login.html';
}
if (!localStorage.getItem('token') || localStorage.getItem('user_role') !== PAGE_ROLE) signOut();

function showName(name) {
    const words = name.replace(/^(Prof|Dr|Engr|Mr|Ms|Mrs)\.?\s+/i, '').split(/\s+/).filter(Boolean);
    const initials = (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0, 2)).toUpperCase();
    document.querySelectorAll('.user-avatar-initials').forEach(e => e.textContent = initials);
    document.querySelector('.hero-name').textContent = name + '!';
    document.querySelector('.account-name').textContent = name;
    document.querySelector('.account-panel-header p').textContent = name;
}
showName(localStorage.getItem('username') || 'User');

document.querySelectorAll('[data-logout]').forEach(b => b.addEventListener('click', logout));
// Links without a feature behind them stay on the page.
document.addEventListener('click', e => { if (e.target.closest('a[href="#"]')) e.preventDefault(); });
document.querySelectorAll('[data-open-modal]').forEach(b => b.addEventListener('click', () => {
    if (typeof closeMobileSidebar === 'function') closeMobileSidebar(false);
    document.getElementById(b.dataset.openModal)?.showModal();
}));
document.querySelectorAll('[data-close-modal]').forEach(b => b.addEventListener('click', () => b.closest('dialog')?.close()));
document.querySelectorAll('dialog.list-modal').forEach(d => d.addEventListener('click', e => { if (e.target === d) d.close(); }));

// Presentation only: links still navigate through the existing Laravel routes.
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

