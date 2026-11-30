// Shared by the pages that send or answer adviser requests. Load it after shell.js.
const REQUESTS_API = 'http://localhost:8000/api/requests';

function requestAuth(json) {
    const headers = { Authorization: `Bearer ${localStorage.getItem('token')}` };
    if (json) headers['Content-Type'] = 'application/json';
    return headers;
}

// A styled yes/no pop-up (uses the .confirm-dialog styles in design.css).
// Resolves with true if the person confirms, or false if they cancel.
function askToConfirm({ title, text, okText, danger = false }) {
    return new Promise(resolve => {
        const box = document.createElement('dialog');
        box.className = 'confirm-dialog';
        box.innerHTML = '<h2></h2><p></p>'
            + '<div class="confirm-dialog-actions">'
            + '<button type="button" class="button button-secondary" data-cancel>Cancel</button>'
            + '<button type="button" class="button" data-ok></button></div>';
        // textContent keeps names and titles typed by users from being run as HTML.
        box.querySelector('h2').textContent = title;
        box.querySelector('p').textContent = text;
        const ok = box.querySelector('[data-ok]');
        ok.textContent = okText;
        ok.classList.add(danger ? 'button-danger' : 'button-primary');
        document.body.append(box);

        let answer = false;
        ok.addEventListener('click', () => { answer = true; box.close(); });
        box.querySelector('[data-cancel]').addEventListener('click', () => box.close());
        box.addEventListener('click', e => { if (e.target === box) box.close(); });
        box.addEventListener('close', () => { box.remove(); resolve(answer); });
        box.showModal();
        ok.focus();
    });
}

// Reads the server's error message, or a general one if there is none.
async function requestError(response) {
    const data = await response.json().catch(() => ({}));
    return typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.';
}

// Student: asks an adviser to be their research adviser. Returns true when the request was sent.
async function sendAdviserRequest(adviser, projectTitle) {
    if (!projectTitle.trim()) {
        alert('Enter your research title and search again before sending a request.');
        return false;
    }
    const confirmed = await askToConfirm({
        title: `Send a request to ${adviser.name}?`,
        text: `Research title: ${projectTitle}. They can accept or decline. You can have one pending request at a time.`,
        okText: 'Send request',
    });
    if (!confirmed) return false;
    try {
        const response = await fetch(REQUESTS_API, {
            method: 'POST', headers: requestAuth(true),
            body: JSON.stringify({ adviser_id: adviser.id, project_title: projectTitle })
        });
        if (response.status === 401) { signOut(); return false; }
        if (!response.ok) { alert(await requestError(response)); return false; }
        alert(`Your request was sent to ${adviser.name}. You can follow it on the Adviser Requests page.`);
        return true;
    } catch {
        alert('Could not reach the server.');
        return false;
    }
}
