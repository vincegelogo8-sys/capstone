// Shared by the pages that open a concept proposal. Load it after shell.js.
const PROPOSAL_API = 'http://localhost:8000/api/proposals';

function proposalAuth() {
    return { Authorization: `Bearer ${localStorage.getItem('token')}` };
}

// The server needs your login to send the file, so a plain link would not work.
// This downloads it with the login, then shows it in a new tab.
async function viewProposal(studentId) {
    const tab = window.open('', '_blank'); // opened right away so it is not blocked as a pop-up
    if (tab) { tab.opener = null; tab.document.body.textContent = 'Opening proposal...'; }
    try {
        const response = await fetch(`${PROPOSAL_API}/${Number(studentId)}/file`, { headers: proposalAuth() });
        if (response.status === 401) { if (tab) tab.close(); signOut(); return; }
        if (!response.ok) throw new Error(response.status === 404
            ? 'This proposal is not available to you or no longer exists.'
            : 'Could not open the proposal.');
        const url = URL.createObjectURL(new Blob([await response.blob()], { type: 'application/pdf' }));
        if (tab) {
            tab.location.href = url;
        } else {
            const link = document.createElement('a');
            link.href = url;
            link.download = 'concept-proposal.pdf';
            link.click();
        }
        setTimeout(() => URL.revokeObjectURL(url), 10 * 60 * 1000);
    } catch (error) {
        if (tab) tab.close();
        alert(error instanceof TypeError ? 'Cannot reach the server.' : error.message);
    }
}
