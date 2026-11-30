// Navigation for landing.html.

// 1. Highlight the section the visitor is looking at.
const sectionLinks = [...document.querySelectorAll('.landing-nav a[href^="#"]')];

function highlightSection() {
    let current = sectionLinks[0];
    sectionLinks.forEach(link => {
        const section = document.querySelector(link.getAttribute('href'));
        if (section && section.getBoundingClientRect().top <= window.innerHeight / 3) current = link;
    });
    // The last section may be too short to reach the top of the screen.
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
        current = sectionLinks[sectionLinks.length - 1];
    }
    sectionLinks.forEach(link => {
        if (link === current) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
    });
}
window.addEventListener('scroll', highlightSection, { passive: true });
highlightSection();

// 2. If someone is already signed in, show "Dashboard" instead of "Login".
const dashboards = { student: 'student_dashboard.html', teacher: 'teacher_dashboard.html', admin: 'admin_dashboard.html' };
// The admin landing page only offers the admin dashboard, and the public one never offers it.
const adminPage = document.body.dataset.portal === 'admin';
const role = localStorage.getItem('user_role');
const home = localStorage.getItem('token') && (adminPage ? role === 'admin' : role !== 'admin') && dashboards[role];

if (home) {
    const login = document.querySelector('.landing-login');
    login.href = home;
    login.textContent = 'Dashboard';
    const button = document.querySelector('.landing-contact-link');
    button.href = home;
    button.textContent = 'Go to dashboard';
}
