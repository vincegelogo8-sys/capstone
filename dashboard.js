// Fills the dashboards (and the assignments pop-up) with data from the server.
const element = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
};

function dayLabel(date) {
    const startOfDay = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days === 0) return 'Today';
    if (days === 1) return 'Yesterday';
    return date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
}

function assignmentItem(a) {
    const item = element('li', undefined, 'timeline-item');
    const meta = element('p', undefined, 'timeline-meta');
    const who = PAGE_ROLE === 'student' ? a.adviser_name
        : PAGE_ROLE === 'admin' ? `${a.student_username} · ${a.adviser_name}` : a.student_username;
    const time = new Date(a.assigned_at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
    meta.textContent = `${who} · Active · ${time}`;
    item.append(element('p', a.project_title || 'Untitled project', 'timeline-title'), meta);
    return item;
}

function requestItem(r) {
    const item = element('li', undefined, 'timeline-item');
    const meta = element('p', undefined, 'timeline-meta');
    const who = PAGE_ROLE === 'student' ? r.adviser_name
        : PAGE_ROLE === 'admin' ? `${r.student_name} · ${r.adviser_name}` : r.student_name;
    const time = new Date(r.created_at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
    meta.textContent = `${who} · ${r.status[0].toUpperCase() + r.status.slice(1)} · ${time}`;
    item.append(element('p', r.project_title || 'Untitled project', 'timeline-title'), meta);
    return item;
}

function timelineGroups(rows, makeItem = assignmentItem, dateField = 'assigned_at') {
    const groups = new Map();
    rows.forEach(a => {
        const label = dayLabel(new Date(a[dateField]));
        if (!groups.has(label)) groups.set(label, []);
        groups.get(label).push(a);
    });
    return [...groups].map(([label, list]) => {
        const group = element('li', undefined, 'timeline-group');
        const items = element('ul');
        items.append(...list.map(makeItem));
        group.append(element('h4', label), items);
        return group;
    });
}

const emptyText = text => element('li', text, 'timeline-meta');

function setTile(label, value, note) {
    document.querySelectorAll('.dash-tile').forEach(tile => {
        if (tile.querySelector('dt').textContent.trim() !== label) return;
        const dd = tile.querySelector('dd');
        dd.textContent = value;
        dd.className = typeof value === 'string' ? 'is-text' : '';
        if (note) dd.appendChild(element('span', note, 'dash-tile-note'));
    });
}

function setRing(fraction, text) {
    const circle = document.querySelector('.dash-ring-value');
    const length = 2 * Math.PI * 52;
    circle.setAttribute('stroke-dasharray', `${(Math.min(fraction, 1) * length).toFixed(2)} ${length.toFixed(2)}`);
    circle.style.visibility = fraction > 0 ? 'visible' : 'hidden';
    document.querySelector('.dash-ring strong').textContent = text;
}

function fillDashboard(data) {
    const assignments = data.assignments;
    if (!document.querySelector('.dash-grid')) return;

    const requests = data.requests || [];
    // Proposals are not counted by the system yet, so they are zero.
    ['Research Proposals', 'Awaiting Analysis', 'Proposals without an adviser']
        .forEach(label => setTile(label, 0));
    setTile('Pending Requests', requests.filter(r => r.status === 'pending').length);
    setTile('Active Assignments', assignments.length);

    if (PAGE_ROLE === 'teacher') {
        const { current_slots: used, max_slots: max } = data.load;
        setRing(max ? used / max : 0, `${used}/${max}`);
        setTile('Advisory Load', `${used} / ${max} · ${used < max ? 'AVAILABLE' : 'FULL'}`);
    } else {
        setRing(0, '0%');
    }
    if (PAGE_ROLE === 'admin') {
        setTile('Student Accounts', `${data.accounts.student} active`, `${data.deactivated.student} deactivated`);
        setTile('Faculty Accounts', `${data.accounts.teacher} active`, `${data.deactivated.teacher} deactivated`);
    }

    document.querySelectorAll('.dash-activity').forEach(card => {
        const heading = card.querySelector('h3').textContent.trim();
        const list = card.querySelector('.timeline');
        if (heading === 'Recent Assignments') {
            list.replaceChildren(...timelineGroups(assignments.slice(0, 3)));
            if (!assignments.length) list.append(emptyText('No assignments yet.'));
        } else if (heading === 'Recent Requests') {
            list.replaceChildren(...timelineGroups(requests.slice(0, 3), requestItem, 'created_at'));
            if (!requests.length) list.append(emptyText('No requests yet.'));
        } else {
            list.replaceChildren(emptyText('No proposals yet.'));
        }
    });

    // "Active Assignments" tile opens the full list.
    document.querySelectorAll('.dash-tile dt a').forEach(link => {
        const label = link.textContent.trim();
        if (label === 'Active Assignments') link.onclick = () => document.getElementById('all-assignments-modal')?.showModal();
        if (label === 'Pending Requests') link.href = 'requests.html';
        if (PAGE_ROLE === 'admin' && label === 'Student Accounts') link.href = 'accounts.html';
        if (PAGE_ROLE === 'admin' && label === 'Faculty Accounts') link.href = 'accounts.html#teacher';
    });
}

function fillModals(assignments, requests = []) {
    document.querySelectorAll('dialog.list-modal').forEach(dialog => {
        const rows = { 'all-assignments-modal': assignments, 'all-requests-modal': requests }[dialog.id] || [];
        const list = element('ul');
        list.append(...rows.map(dialog.id === 'all-requests-modal' ? requestItem : assignmentItem));
        if (!list.children.length) list.append(emptyText('Nothing to show yet.'));
        dialog.querySelector('.list-modal-count').textContent = `(${rows.length})`;
        dialog.querySelector('.list-modal-body').replaceChildren(list);
    });
}

async function loadDashboard() {
    try {
        const response = await fetch('http://localhost:8000/api/dashboard', {
            headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
        });
        if (response.status === 401) return signOut();
        if (!response.ok) throw new Error();
        const data = await response.json();
        showName(data.name);
        fillDashboard(data);
        fillModals(data.assignments, data.requests);
    } catch {
        document.querySelectorAll('.timeline').forEach(list =>
            list.replaceChildren(emptyText('Cannot reach the server. Check that the backend is running.')));
    }
}

// The assignments menu item also appears on pages other than the dashboard.
loadDashboard();
document.querySelectorAll('[data-open-modal="all-assignments-modal"]').forEach(b => b.addEventListener('click', loadDashboard));
