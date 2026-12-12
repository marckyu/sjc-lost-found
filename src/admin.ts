import { getCurrentUser, signOut } from './auth';
import {
    watchItems, verifyItem, sendNotification, markAsRecovered, watchNotifications,
    watchClaims, approveClaim, rejectClaim,
    watchAllAdminMessages, getAdminMessagesForThread,
    buildAdminThreads, markAdminThreadAsRead, getUsersByIds,
    watchUnreadMessages, getAllMatches, confirmMatch, rejectMatch
} from './db';
import { sendAdminMessageOffline } from './offline/wrappers';
import { showToast, escapeHtml, formatDate } from './ui';
import { runMatching } from './matcher';
import type { Item, User, Notification, Claim, AdminMessage, AdminThread, Match } from './types';

let currentUser: User | null = null;
let allItems: Item[] = [];
let allClaims: Claim[] = [];
let allAdminMessages: AdminMessage[] = [];
let allAdminThreads: AdminThread[] = [];
let allMatches: Match[] = [];
let activeThread: AdminThread | null = null;
let notifUnsubscribe: (() => void) | null = null;
let adminMsgsUnsubscribe: (() => void) | null = null;
let msgUnreadUnsub: (() => void) | null = null;
let threadMsgsUnsubscribe: (() => void) | null = null;
let activeClaim: Claim | null = null;
let userMsgUnread = 0;
let adminMsgUnread = 0;

let userCache = new Map<string, { fullname: string; avatar: string }>();

// ---------------------------------------------------------------------------
// Presentation helpers (markup only, no behaviour)
// ---------------------------------------------------------------------------
const svgIcon = (paths: string, size = 20, stroke = 1.75): string =>
    `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;

const ICON_SCAN = '<path d="M3 7V5a2 2 0 0 1 2-2h2"></path><path d="M17 3h2a2 2 0 0 1 2 2v2"></path><path d="M21 17v2a2 2 0 0 1-2 2h-2"></path><path d="M7 21H5a2 2 0 0 1-2-2v-2"></path><circle cx="12" cy="12" r="3"></circle><path d="m16 16-1.9-1.9"></path>';
const ICON_INBOX = '<path d="M22 12h-6l-2 3h-4l-2-3H2"></path><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"></path>';
const ICON_SHIELD = '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"></path><path d="m9 12 2 2 4-4"></path>';
const ICON_SEARCH_X = '<path d="m13.5 8.5-5 5"></path><path d="m8.5 8.5 5 5"></path><circle cx="11" cy="11" r="8"></circle><path d="m21 21-4.3-4.3"></path>';
const ICON_IMAGE = '<rect width="18" height="18" x="3" y="3" rx="2" ry="2"></rect><circle cx="9" cy="9" r="2"></circle><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"></path>';

// Same markup as the button in pages/admin.html, used to restore it after a scan.
const RUN_AI_HTML = `${svgIcon(ICON_SCAN, 16, 2)} Run AI Match`;

function emptyState(opts: { icon: string; title: string; body: string; extra?: string }): string {
    return `
        <div class="empty-state">
            <span class="empty-icon">${svgIcon(opts.icon)}</span>
            <p class="empty-title">${opts.title}</p>
            <p class="empty-body">${opts.body}</p>
            ${opts.extra || ''}
        </div>
    `;
}

const itemsList = document.getElementById('itemsList');
const claimsList = document.getElementById('claimsList');
const inquiryList = document.getElementById('inquiryList');
const inquiryMessages = document.getElementById('inquiryMessages');
const inquiryEmpty = document.getElementById('inquiryEmpty');
const inquiryActive = document.getElementById('inquiryActive');
const inquiryHeaderName = document.getElementById('inquiryHeaderName');
const inquiryHeaderItem = document.getElementById('inquiryHeaderItem');
const inquiryReplyForm = document.getElementById('inquiryReplyForm') as HTMLFormElement | null;
const inquiryReplyInput = document.getElementById('inquiryReplyInput') as HTMLInputElement | null;
const aiMatchesList = document.getElementById('aiMatchesList');

function renderStats(): void {
    const total = document.getElementById('totalItems');
    const lost = document.getElementById('lostItems');
    const found = document.getElementById('foundItems');
    const verified = document.getElementById('verifiedItems');
    const recovered = document.getElementById('recoveredItems');

    if (total) total.textContent = String(allItems.length);
    if (lost) lost.textContent = String(allItems.filter(i => i.status === 'lost' && !i.recovered).length);
    if (found) found.textContent = String(allItems.filter(i => i.status === 'found' && !i.recovered).length);
    if (verified) verified.textContent = String(allItems.filter(i => i.verified && !i.recovered).length);
    if (recovered) recovered.textContent = String(allItems.filter(i => i.recovered).length);
}

async function loadMatchesData(): Promise<void> {
    try {
        allMatches = await getAllMatches();
        renderAiMatches();
    } catch (err) {
        console.error('Failed to load AI matches:', err);
        if (aiMatchesList && aiMatchesList.querySelector('.skeleton-stack')) {
            aiMatchesList.innerHTML = emptyState({
                icon: ICON_SCAN,
                title: 'Couldn\u2019t load matches',
                body: 'Check your connection, then reload the page. You can still run AI Match.'
            });
        }
    }
}

function renderAiMatches(): void {
    if (!aiMatchesList) return;

    const pendingMatches = allMatches.filter(m => m.status === 'pending' || m.status === 'confirmed');
    const countEl = document.getElementById('aiMatchesCount');
    if (countEl) countEl.textContent = String(pendingMatches.length);

    if (pendingMatches.length === 0) {
        aiMatchesList.innerHTML = emptyState({
            icon: ICON_SCAN,
            title: 'No potential matches yet',
            body: 'Run AI Match to compare lost and found reports by description and photo. Likely pairs appear here for you to confirm or dismiss.',
            extra: '<ol class="empty-steps"><li>Run AI Match, or verify a new report</li><li>Review each suggested pair</li><li>Confirm real matches, dismiss the rest</li></ol>'
        });
        return;
    }

    aiMatchesList.innerHTML = pendingMatches.map(match => {
        const lostItem = allItems.find(i => i.id === match.lostItemId);
        const foundItem = allItems.find(i => i.id === match.foundItemId);
        
        if (!lostItem || !foundItem) return '';

        const isConfirmed = match.status === 'confirmed';
        const statusBadge = isConfirmed
            ? '<span class="status-badge status-verified">Confirmed</span>'
            : '<span class="status-badge status-pending">Needs Review</span>';

        const actionsHtml = isConfirmed
            ? `<span class="match-confirmed">Match confirmed</span>`
            : `
                <button class="btn btn-sm" type="button" data-match-action="confirm" data-id="${match.id}">Confirm</button>
                <button class="btn btn-sm btn-secondary" type="button" data-match-action="reject" data-id="${match.id}">Dismiss</button>
            `;

        return `
            <article class="match-card">
                <div class="match-head">
                    <span class="match-score">${match.confidenceScore}% match</span>
                    ${statusBadge}
                    <small class="claim-date">${formatDate(match.createdAt)}</small>
                </div>
                <ul class="match-pair">
                    <li>
                        <span class="type-chip lost">Lost</span>
                        <div>
                            <strong>${escapeHtml(lostItem.itemName)}</strong>
                            <span class="muted">${escapeHtml(lostItem.location)}</span>
                        </div>
                    </li>
                    <li>
                        <span class="type-chip found">Found</span>
                        <div>
                            <strong>${escapeHtml(foundItem.itemName)}</strong>
                            <span class="muted">${escapeHtml(foundItem.location)}</span>
                        </div>
                    </li>
                </ul>
                <p class="match-reason"><strong>Why:</strong> ${escapeHtml(match.matchReason)}</p>
                <div class="claim-actions">${actionsHtml}</div>
            </article>
        `;
    }).join('');

    aiMatchesList.querySelectorAll<HTMLButtonElement>('[data-match-action]').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            const action = btn.dataset.matchAction;
            if (!id || !action) return;

            btn.disabled = true;

            try {
                if (action === 'confirm') {
                    await confirmMatch(id);
                    showToast('Match confirmed!', 'success');
                } else if (action === 'reject') {
                    await rejectMatch(id);
                    showToast('Match dismissed.', 'info');
                }
                await loadMatchesData();
            } catch (err) {
                console.error(err);
                showToast('Action failed.', 'error');
                btn.disabled = false;
            }
        });
    });
}

function renderClaims(): void {
    if (!claimsList) return;

    const pending = allClaims.filter(c => c.status === 'pending');
    const countEl = document.getElementById('claimsCount');
    if (countEl) countEl.textContent = String(pending.length);

    if (allClaims.length === 0) {
        claimsList.innerHTML = emptyState({
            icon: ICON_SHIELD,
            title: 'No claim requests',
            body: 'When someone claims an item, their proof of ownership will show up here for you to review.'
        });
        return;
    }

    claimsList.innerHTML = allClaims.map(claim => {
        let statusClass = 'status-pending';
        let statusText = 'Pending';

        if (claim.status === 'approved') {
            statusClass = 'status-approved';
            statusText = 'Approved';
        } else if (claim.status === 'rejected') {
            statusClass = 'status-rejected';
            statusText = 'Rejected';
        }

        const item = allItems.find(i => i.id === claim.itemId);
        const itemThumb = item && item.imageUrls.length > 0
            ? `<img class="claim-thumb" src="${escapeHtml(item.imageUrls[0])}" alt="" width="44" height="44" loading="lazy">`
            : `<span class="thumb-empty" aria-hidden="true">${svgIcon(ICON_IMAGE, 18)}</span>`;

        const info = userCache.get(claim.userId);
        const avatar = info?.avatar;
        const initial = (claim.userName || '?').charAt(0).toUpperCase();

        const claimantAvatar = avatar
            ? `<img src="${escapeHtml(avatar)}" alt="" class="claim-claimant-avatar">`
            : `<span class="claim-claimant-avatar">${escapeHtml(initial)}</span>`;

        let actionsHtml = '';
        if (claim.status === 'pending') {
            actionsHtml = `
                <button class="btn btn-sm" type="button" data-claim-action="review" data-id="${claim.id}">Review Claim</button>
            `;
        }

        return `
            <article class="claim-card">
                <div class="claim-head">
                    ${itemThumb}
                    <div class="claim-head-main">
                        <strong class="claim-item-name">${escapeHtml(claim.itemName)}</strong>
                        <small class="claim-date">${formatDate(claim.createdAt)}</small>
                    </div>
                    <span class="status-badge ${statusClass}">${statusText}</span>
                </div>
                <div class="claim-claimant-row">
                    ${claimantAvatar}
                    <div class="claim-claimant-meta">
                        <span class="claim-claimant-name">${escapeHtml(claim.userName)}</span>
                        <span class="claim-claimant-sub">${escapeHtml(claim.contactNumber)} · ${escapeHtml(claim.userEmail)}</span>
                    </div>
                </div>
                <div class="claim-proof">
                    <span class="claim-label">Proof of Ownership</span>
                    <p>${escapeHtml(claim.proof)}</p>
                </div>
                ${claim.adminNote ? `<div class="claim-admin-note"><strong>Admin Note:</strong> ${escapeHtml(claim.adminNote)}</div>` : ''}
                <div class="claim-actions">${actionsHtml}</div>
            </article>
        `;
    }).join('');

    claimsList.querySelectorAll<HTMLButtonElement>('[data-claim-action="review"]').forEach(btn => {
        btn.addEventListener('click', () => {
            const id = btn.dataset.id;
            if (!id) return;
            const claim = allClaims.find(c => c.id === id);
            if (!claim) return;
            openReviewModal(claim);
        });
    });
}

function renderInquiryList(): void {
    if (!inquiryList) return;

    const unreadTotal = allAdminThreads.reduce((sum, t) => sum + t.unreadCount, 0);
    const countEl = document.getElementById('inquiryCount');
    if (countEl) countEl.textContent = String(unreadTotal);

    if (allAdminThreads.length === 0) {
        inquiryList.innerHTML = '<div class="empty-state"><p>No inquiries yet.</p></div>';
        return;
    }

    inquiryList.innerHTML = allAdminThreads.map(thread => {
        const isActive = activeThread?.userId === thread.userId && activeThread?.itemId === thread.itemId;
        const initial = (thread.userName || '?').charAt(0).toUpperCase();
        const info = userCache.get(thread.userId);
        const avatar = info?.avatar;

        const avatarHtml = avatar
            ? `<img src="${avatar}" alt="${escapeHtml(thread.userName)}">`
            : escapeHtml(initial);

        const preview = thread.lastMessage.length > 40
            ? thread.lastMessage.substring(0, 40) + '…'
            : thread.lastMessage;
        const time = formatDate(thread.lastMessageAt);
        const unreadBadge = thread.unreadCount > 0
            ? `<span class="inquiry-unread">${thread.unreadCount}</span>`
            : '';

        return `
            <button class="inquiry-item ${isActive ? 'active' : ''}"
                    data-user-id="${thread.userId}"
                    data-item-id="${thread.itemId}"
                    type="button">
                <span class="inquiry-avatar">${avatarHtml}</span>
                <span class="inquiry-info">
                    <span class="inquiry-top">
                        <strong>${escapeHtml(thread.userName)} ${unreadBadge}</strong>
                        <small>${time}</small>
                    </span>
                    <span class="inquiry-preview">${escapeHtml(preview)}</span>
                    <span class="inquiry-item-name">Re: ${escapeHtml(thread.itemName)}</span>
                </span>
            </button>
        `;
    }).join('');

    inquiryList.querySelectorAll<HTMLElement>('[data-user-id]').forEach(btn => {
        btn.addEventListener('click', () => {
            const userId = btn.dataset.userId;
            const itemId = btn.dataset.itemId;
            if (!userId || !itemId) return;
            const thread = allAdminThreads.find(t => t.userId === userId && t.itemId === itemId);
            if (!thread) return;
            openInquiryThread(thread);
        });
    });
}

function openInquiryThread(thread: AdminThread): void {
    if (threadMsgsUnsubscribe) {
        threadMsgsUnsubscribe();
        threadMsgsUnsubscribe = null;
    }

    activeThread = thread;

    if (inquiryHeaderName) inquiryHeaderName.textContent = thread.userName;
    if (inquiryHeaderItem) inquiryHeaderItem.textContent = `${thread.userEmail} — Re: ${thread.itemName}`;

    if (inquiryEmpty) inquiryEmpty.hidden = true;
    if (inquiryActive) inquiryActive.hidden = false;

    renderInquiryList();

    threadMsgsUnsubscribe = watchAdminMessagesForThread(thread.userId, thread.itemId, (msgs) => {
        renderThreadMessages(msgs);
    });

    markAdminThreadAsRead(thread.userId, thread.itemId, 'admin').catch(err => {
        console.error('Failed to mark as read:', err);
    });
}

function renderThreadMessages(msgs: AdminMessage[]): void {
    if (!inquiryMessages) return;

    if (msgs.length === 0) {
        inquiryMessages.innerHTML = '<div class="inquiry-empty" style="padding:20px;"><p>No messages yet.</p></div>';
        return;
    }

    inquiryMessages.innerHTML = msgs.map(m => {
        const isAdmin = m.senderRole === 'admin';
        return `
            <div class="inquiry-bubble ${isAdmin ? 'admin' : 'user'}" data-msg-id="${m.id}">
                ${!isAdmin ? `<span class="inquiry-bubble-sender">${escapeHtml(m.userName)}</span>` : ''}
                <p class="inquiry-bubble-text">${escapeHtml(m.text)}</p>
                <small class="inquiry-bubble-time">${formatDate(m.createdAt)}</small>
            </div>
        `;
    }).join('');

    inquiryMessages.scrollTop = inquiryMessages.scrollHeight;
}

function watchAdminMessagesForThread(
    uid: string,
    itemId: string,
    callback: (msgs: AdminMessage[]) => void
): () => void {
    let stopped = false;
    let unsub: (() => void) | null = null;

    const load = async () => {
        try {
            const msgs = await getAdminMessagesForThread(uid, itemId);
            if (!stopped) callback(msgs);
        } catch (err) {
            console.error('Failed to load thread:', err);
        }
    };

    load();

    import('./db').then((mod) => {
        unsub = mod.watchAllAdminMessages((allMsgs) => {
            const filtered = allMsgs
                .filter(m => m.userId === uid && m.itemId === itemId)
                .sort((a, b) => a.createdAt.getTime() - b.createdAt.getTime());
            if (!stopped) callback(filtered);
        });
    });

    return () => {
        stopped = true;
        if (unsub) unsub();
    };
}

function openReviewModal(claim: Claim): void {
    const modal = document.getElementById('reviewModal');
    const info = document.getElementById('reviewClaimInfo');
    const noteInput = document.getElementById('reviewNote') as HTMLTextAreaElement | null;
    if (!modal || !info) return;

    activeClaim = claim;
    if (noteInput) noteInput.value = '';

    info.innerHTML = `
        <div class="review-row">
            <span class="review-label">Item</span>
            <span class="review-value">${escapeHtml(claim.itemName)}</span>
        </div>
        <div class="review-row">
            <span class="review-label">Claimant</span>
            <span class="review-value">${escapeHtml(claim.userName)}</span>
        </div>
        <div class="review-row">
            <span class="review-label">Contact</span>
            <span class="review-value">${escapeHtml(claim.contactNumber)}</span>
        </div>
        <div class="review-row">
            <span class="review-label">Proof</span>
            <span class="review-value">${escapeHtml(claim.proof)}</span>
        </div>
    `;

    modal.hidden = false;
    document.body.style.overflow = 'hidden';
}

function closeReviewModal(): void {
    const modal = document.getElementById('reviewModal');
    if (!modal) return;
    modal.hidden = true;
    document.body.style.overflow = '';
    activeClaim = null;
}

async function handleApprove(): Promise<void> {
    if (!activeClaim || !currentUser) return;
    const noteInput = document.getElementById('reviewNote') as HTMLTextAreaElement | null;
    const note = noteInput?.value.trim() || '';

    const approveBtn = document.getElementById('approveBtn') as HTMLButtonElement | null;
    if (approveBtn) approveBtn.disabled = true;

    try {
        // The server approves, notifies the claimant, marks the item recovered and opens the chat.
        await approveClaim(activeClaim.id, currentUser.uid, note);

        showToast('Claim approved successfully.', 'success');
        closeReviewModal();
    } catch (err) {
        console.error(err);
        showToast('Failed to approve claim.', 'error');
    } finally {
        if (approveBtn) approveBtn.disabled = false;
    }
}

async function handleReject(): Promise<void> {
    if (!activeClaim || !currentUser) return;
    const noteInput = document.getElementById('reviewNote') as HTMLTextAreaElement | null;
    const note = noteInput?.value.trim() || '';

    const rejectBtn = document.getElementById('rejectBtn') as HTMLButtonElement | null;
    if (rejectBtn) rejectBtn.disabled = true;

    try {
        await rejectClaim(activeClaim.id, currentUser.uid, note);

        showToast('Claim rejected.', 'info');
        closeReviewModal();
    } catch (err) {
        console.error(err);
        showToast('Failed to reject claim.', 'error');
    } finally {
        if (rejectBtn) rejectBtn.disabled = false;
    }
}

function getFilteredItems(): Item[] {
    const searchEl = document.getElementById('tableSearch') as HTMLInputElement | null;
    const filterEl = document.getElementById('statusFilter') as HTMLSelectElement | null;
    const search = searchEl?.value.toLowerCase().trim() || '';
    const filter = filterEl?.value || 'all';

    let filtered = allItems;

    if (search) {
        filtered = filtered.filter(i =>
            i.itemName.toLowerCase().includes(search) ||
            i.userName.toLowerCase().includes(search) ||
            i.userEmail.toLowerCase().includes(search) ||
            i.location.toLowerCase().includes(search)
        );
    }

    if (filter === 'lost') {
        filtered = filtered.filter(i => i.status === 'lost' && !i.recovered);
    } else if (filter === 'found') {
        filtered = filtered.filter(i => i.status === 'found' && !i.recovered);
    } else if (filter === 'verified') {
        filtered = filtered.filter(i => i.verified && !i.recovered);
    } else if (filter === 'pending') {
        filtered = filtered.filter(i => !i.verified && !i.recovered);
    } else if (filter === 'recovered') {
        filtered = filtered.filter(i => i.recovered);
    }

    return filtered;
}

function clearItemFilters(): void {
    const searchEl = document.getElementById('tableSearch') as HTMLInputElement | null;
    const filterEl = document.getElementById('statusFilter') as HTMLSelectElement | null;
    if (searchEl) searchEl.value = '';
    if (filterEl) filterEl.value = 'all';
    renderTable();
    searchEl?.focus();
}

function renderTable(): void {
    if (!itemsList) return;

    const filtered = getFilteredItems();

    const resultCount = document.getElementById('itemsResultCount');
    if (resultCount) {
        resultCount.textContent = allItems.length === 0
            ? ''
            : `Showing ${filtered.length} of ${allItems.length} ${allItems.length === 1 ? 'item' : 'items'}`;
    }

    if (filtered.length === 0) {
        if (allItems.length === 0) {
            itemsList.innerHTML = emptyState({
                icon: ICON_INBOX,
                title: 'No items reported yet',
                body: 'Lost and found reports from the SJC community will appear here as soon as they are submitted.'
            });
        } else {
            itemsList.innerHTML = emptyState({
                icon: ICON_SEARCH_X,
                title: 'No items match your search',
                body: 'Try a different keyword or status.',
                extra: '<button class="btn btn-secondary btn-sm" type="button" data-clear-filters>Clear Filters</button>'
            });
            itemsList.querySelector('[data-clear-filters]')?.addEventListener('click', clearItemFilters);
        }
        return;
    }

    let html = `
        <table class="items-table" role="table">
            <thead>
                <tr role="row">
                    <th scope="col" role="columnheader">Item</th>
                    <th scope="col" role="columnheader">Status</th>
                    <th scope="col" role="columnheader">Reported By</th>
                    <th scope="col" role="columnheader">Date</th>
                    <th scope="col" role="columnheader">Actions</th>
                </tr>
            </thead>
            <tbody>
    `;

    filtered.forEach(item => {
        let statusClass = 'status-pending';
        let statusText = 'Pending';

        if (item.recovered) {
            statusClass = 'status-recovered';
            statusText = 'Recovered';
        } else if (item.verified) {
            statusClass = 'status-verified';
            statusText = 'Verified';
        } else if (item.status === 'lost') {
            statusClass = 'status-lost';
            statusText = 'Lost';
        } else if (item.status === 'found') {
            statusClass = 'status-found';
            statusText = 'Found';
        }

        const imageCell =
            item.imageUrls.length > 0
                ? `<button type="button" class="thumb-btn" data-image-src="${escapeHtml(item.imageUrls[0])}" aria-label="View photo of ${escapeHtml(item.itemName)}"><img class="image-thumb" src="${escapeHtml(item.imageUrls[0])}" alt="" width="44" height="44" loading="lazy"></button>`
                : `<span class="thumb-empty" aria-hidden="true">${svgIcon(ICON_IMAGE, 18)}</span>`;

        let actionsHtml = '';

        if (!item.recovered) {
            if (!item.verified) {
                actionsHtml += `<button class="btn btn-sm" type="button" data-action="verify" data-id="${item.id}">Verify</button>`;
            }
            if (item.verified) {
                actionsHtml += `<button class="btn btn-sm" type="button" data-action="recover" data-id="${item.id}">Mark Recovered</button>`;
            }
            actionsHtml += `<button class="btn btn-sm btn-secondary" type="button" data-action="notify" data-id="${item.id}">Notify</button>`;
        }

        const info = userCache.get(item.userId);
        const avatar = info?.avatar;
        const initial = (item.userName || '?').charAt(0).toUpperCase();

        const reporterAvatar = avatar
            ? `<img src="${escapeHtml(avatar)}" alt="" class="table-avatar">`
            : `<span class="table-avatar">${escapeHtml(initial)}</span>`;

        html += `
            <tr role="row">
                <td data-label="Item" role="cell">
                    <div class="item-cell">
                        ${imageCell}
                        <div class="item-text">
                            <span class="cell-title">${escapeHtml(item.itemName)}</span>
                            <span class="cell-meta"><span class="meta-category">${escapeHtml(item.category)}</span><span aria-hidden="true">·</span><span>${escapeHtml(item.location)}</span></span>
                        </div>
                    </div>
                </td>
                <td data-label="Status" role="cell"><span class="status-badge ${statusClass}">${statusText}</span></td>
                <td data-label="Reported by" role="cell">
                    <div class="user-cell">
                        ${reporterAvatar}
                        <div class="user-text">
                            <span class="cell-title">${escapeHtml(item.userName)}</span>
                            <a href="mailto:${escapeHtml(item.userEmail)}" class="contact-link">${escapeHtml(item.userEmail)}</a>
                        </div>
                    </div>
                </td>
                <td data-label="Date" class="cell-date" role="cell">${formatDate(item.createdAt)}</td>
                <td data-label="Actions" class="cell-actions" role="cell">${actionsHtml ? `<div class="row-actions">${actionsHtml}</div>` : ''}</td>
            </tr>
        `;
    });

    html += '</tbody></table>';
    itemsList.innerHTML = html;

    bindActions();
}

function bindActions(): void {
    if (!itemsList) return;

    itemsList.querySelectorAll<HTMLButtonElement>('[data-action]').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            const action = btn.dataset.action;
            if (!id || !action) return;

            const item = allItems.find(i => i.id === id);
            if (!item) return;

            if (action === 'verify') {
                if (!confirm(`Verify "${item.itemName}" as a legitimate report?`)) return;
                try {
                    // The server verifies, runs AI matching, notifies the reporter and opens the thread.
                    const result = await verifyItem(id);
                    if (result.matchesFound > 0) {
                        showToast(`AI found ${result.matchesFound} match(es) for "${item.itemName}".`, 'success');
                        await loadMatchesData();
                    }
                    showToast(`"${item.itemName}" verified successfully.`, 'success');
                } catch (err) {
                    console.error(err);
                    showToast('Failed to verify item.', 'error');
                }
            } else if (action === 'recover') {
                if (!confirm(`Mark "${item.itemName}" as RECOVERED? This means the item has been returned to its owner.`)) return;
                if (!currentUser) return;
                try {
                    // The server also notifies the reporter and opens the thread.
                    await markAsRecovered(id);
                    showToast(`"${item.itemName}" marked as recovered.`, 'success');
                } catch (err) {
                    console.error(err);
                    showToast('Failed to mark item as recovered.', 'error');
                }
            } else if (action === 'notify') {
                openNotifyModal(item);
            }
        });
    });

    itemsList.querySelectorAll<HTMLButtonElement>('.thumb-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const src = btn.dataset.imageSrc;
            if (src) openImageModal(src);
        });
    });
}

async function handleRunAiMatch(): Promise<void> {
    const btn = document.getElementById('testMatchBtn') as HTMLButtonElement | null;
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner"></span> Scanning…';
    }

    showToast('Running AI matching on all items…', 'info');

    try {
        const result = await runMatching();
        await loadMatchesData();

        if (result.created > 0) {
            showToast(`AI found ${result.created} new match(es) in existing items!`, 'success');
        } else if (result.found > 0) {
            showToast('No new matches. Existing matches are listed below.', 'info');
        } else {
            showToast('No matches found.', 'info');
        }
    } catch (err: any) {
        console.error('[admin] AI matching failed:', err);
        showToast(`AI matching failed: ${err?.message || 'Check console'}`, 'error');
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = RUN_AI_HTML;
        }
    }
}

function openNotifyModal(item: Item): void {
    const modal = document.getElementById('notifyModal');
    const toInput = document.getElementById('notifyTo') as HTMLInputElement | null;
    const subjectInput = document.getElementById('notifySubject') as HTMLInputElement | null;
    const messageInput = document.getElementById('notifyMessage') as HTMLTextAreaElement | null;

    if (!modal || !toInput || !subjectInput || !messageInput) return;

    toInput.value = item.userEmail;
    subjectInput.value = `Update about your ${item.itemName}`;
    messageInput.value = `Good news! We have an update about your ${item.itemName}.`;
    modal.dataset.itemId = item.id;
    modal.dataset.userId = item.userId;

    updateCharCounter();
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
}

function closeNotifyModal(): void {
    const modal = document.getElementById('notifyModal');
    if (!modal) return;
    modal.hidden = true;
    document.body.style.overflow = '';
}

function updateCharCounter(): void {
    const messageInput = document.getElementById('notifyMessage') as HTMLTextAreaElement | null;
    const counter = document.getElementById('notifyCounter');
    if (!messageInput || !counter) return;

    const max = Number(messageInput.dataset.max) || 500;
    const len = messageInput.value.length;

    counter.textContent = `${len} / ${max}`;
    counter.classList.remove('warning', 'danger');
    if (len > max) counter.classList.add('danger');
    else if (len > max * 0.8) counter.classList.add('warning');
}

async function handleSendNotification(): Promise<void> {
    const modal = document.getElementById('notifyModal');
    if (!modal) return;

    const itemId = modal.dataset.itemId;
    const userId = modal.dataset.userId;
    const subjectInput = document.getElementById('notifySubject') as HTMLInputElement | null;
    const messageInput = document.getElementById('notifyMessage') as HTMLTextAreaElement | null;
    const sendBtn = document.getElementById('notifySend') as HTMLButtonElement | null;

    if (!itemId || !userId || !subjectInput || !messageInput) return;

    const subject = subjectInput.value.trim();
    const message = messageInput.value.trim();

    if (!subject || !message) {
        showToast('Please fill in both subject and message.', 'warning');
        return;
    }

    if (sendBtn) {
        sendBtn.disabled = true;
        sendBtn.innerHTML = '<span class="spinner"></span> Sending…';
    }

    try {
        const fullText = `${subject} — ${message}`;
        await sendNotification(userId, itemId, fullText);

        const item = allItems.find(i => i.id === itemId);
        if (item) {
            try {
                await sendAdminMessageOffline({
                    userId: item.userId,
                    userName: item.userName,
                    userEmail: item.userEmail,
                    itemId: item.id,
                    itemName: item.itemName,
                    senderRole: 'admin',
                    text: fullText
                });
            } catch (msgErr) {
                console.error('Failed to open admin thread:', msgErr);
            }
        }

        showToast('Notification sent successfully.', 'success');
        closeNotifyModal();
    } catch (err) {
        console.error(err);
        showToast('Failed to send notification.', 'error');
    } finally {
        if (sendBtn) {
            sendBtn.disabled = false;
            sendBtn.textContent = 'Send';
        }
    }
}

async function handleSendAdminReply(): Promise<void> {
    if (!currentUser || !activeThread || !inquiryReplyInput) return;

    const text = inquiryReplyInput.value.trim();
    if (!text) return;

    inquiryReplyInput.value = '';
    inquiryReplyInput.focus();

    try {
        await sendAdminMessageOffline({
            userId: activeThread.userId,
            userName: activeThread.userName,
            userEmail: activeThread.userEmail,
            itemId: activeThread.itemId,
            itemName: activeThread.itemName,
            senderRole: 'admin',
            text
        });
    } catch (err) {
        console.error(err);
        showToast('Failed to send reply.', 'error');
        inquiryReplyInput.value = text;
    }
}

function openImageModal(src: string): void {
    const modal = document.getElementById('imageModal');
    const img = document.getElementById('imageModalImg') as HTMLImageElement | null;
    if (!modal || !img) return;

    img.src = src;
    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
}

function closeImageModal(): void {
    const modal = document.getElementById('imageModal');
    if (!modal) return;
    modal.classList.remove('active');
    document.body.style.overflow = '';
}

function updateBellBadge(notifs: Notification[]): void {
    const unread = notifs.filter(n => !n.read).length;
    const badge = document.getElementById('navBellBadge');
    if (badge) {
        badge.textContent = String(unread);
        badge.hidden = unread === 0;
    }
    document.getElementById('navBell')?.setAttribute(
        'aria-label',
        unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'
    );
}

function renderAvatar(user: User): string {
    if (user.avatar) {
        return `<img src="${user.avatar}" alt="${escapeHtml(user.fullName)}">`;
    }
    return escapeHtml(user.fullName.charAt(0).toUpperCase());
}

function injectMsgBadgeStyles(): void {
    if (document.getElementById('sjc-msg-badge-styles')) return;
    const style = document.createElement('style');
    style.id = 'sjc-msg-badge-styles';
    style.textContent = `
        .nav-msg-badge {
            position: absolute;
            top: 50%;
            right: 12px;
            transform: translateY(-50%);
            min-width: 18px;
            height: 18px;
            padding: 0 5px;
            display: grid;
            place-items: center;
            border-radius: 10px;
            color: #fff;
            background: #dc2626;
            font-size: 10px;
            font-weight: 800;
            line-height: 1;
            box-shadow: 0 2px 6px rgba(220, 38, 38, 0.35);
        }
    `;
    document.head.appendChild(style);
}

function attachMsgBadge(): void {
    document.querySelectorAll<HTMLAnchorElement>('a[href="messages.html"].dashboard').forEach(link => {
        if (link.querySelector('.nav-msg-badge')) return;
        if (getComputedStyle(link).position === 'static') {
            link.style.position = 'relative';
        }
        const badge = document.createElement('span');
        badge.className = 'nav-msg-badge';
        badge.dataset.msgBadge = 'dropdown';
        badge.hidden = true;
        badge.textContent = '0';
        link.appendChild(badge);
    });
}

function refreshMsgBadge(): void {
    const total = userMsgUnread + adminMsgUnread;
    document.querySelectorAll<HTMLElement>('[data-msg-badge]').forEach(b => {
        b.textContent = String(total);
        b.hidden = total === 0;
    });
}

function createAdminProfileModal(): void {
    if (document.getElementById('profileModal')) return;

    const modal = document.createElement('div');
    modal.id = 'profileModal';
    modal.className = 'modal';
    modal.hidden = true;
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.innerHTML = `
        <div class="modal-content profile-modal-content">
            <button class="close-btn" id="closeProfileBtn" type="button" aria-label="Close dialog">&times;</button>
            <div class="profile-modal-header">
                <div class="profile-avatar-large" id="profileAvatarLarge"></div>
                <h2 id="profileName">User</h2>
                <p id="profileEmail">-</p>
                <span class="profile-role-badge admin" id="profileRole">Admin</span>
            </div>
            <div class="profile-modal-menu">
                <a href="items.html" class="profile-menu-item">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="11" cy="11" r="8"></circle>
                        <path d="m21 21-4.3-4.3"></path>
                    </svg>
                    <span>Lost &amp; Found</span>
                    <svg class="menu-chevron" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="9 18 15 12 9 6"></polyline>
                    </svg>
                </a>
                <a href="messages.html" class="profile-menu-item">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                    </svg>
                    <span>Messages</span>
                    <svg class="menu-chevron" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="9 18 15 12 9 6"></polyline>
                    </svg>
                </a>
                <a href="notifications.html" class="profile-menu-item">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path>
                        <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path>
                    </svg>
                    <span>Notifications</span>
                    <svg class="menu-chevron" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="9 18 15 12 9 6"></polyline>
                    </svg>
                </a>
                <button class="profile-menu-item danger" id="profileLogoutBtn" type="button">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
                        <polyline points="16 17 21 12 16 7"></polyline>
                        <line x1="21" y1="12" x2="9" y2="12"></line>
                    </svg>
                    <span>Logout</span>
                    <svg class="menu-chevron" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="9 18 15 12 9 6"></polyline>
                    </svg>
                </button>
            </div>
        </div>
    `;
    document.body.appendChild(modal);

    document.getElementById('closeProfileBtn')?.addEventListener('click', closeAdminProfileModal);
    modal.addEventListener('click', (e) => {
        if (e.target === modal) closeAdminProfileModal();
    });

    document.getElementById('profileLogoutBtn')?.addEventListener('click', async () => {
        closeAdminProfileModal();
        await signOut();
        window.location.href = 'index.html';
    });
}

function openAdminProfileModal(): void {
    if (!currentUser) return;
    const modal = document.getElementById('profileModal');
    if (!modal) return;

    const avatarEl = document.getElementById('profileAvatarLarge');
    const nameEl = document.getElementById('profileName');
    const emailEl = document.getElementById('profileEmail');
    const roleEl = document.getElementById('profileRole');

    if (avatarEl) {
        if (currentUser.avatar) {
            avatarEl.innerHTML = `<img src="${currentUser.avatar}" alt="${escapeHtml(currentUser.fullName)}">`;
        } else {
            avatarEl.textContent = currentUser.fullName.charAt(0).toUpperCase();
        }
    }
    if (nameEl) nameEl.textContent = currentUser.fullName;
    if (emailEl) emailEl.textContent = currentUser.email;
    if (roleEl) roleEl.textContent = 'Admin';

    modal.hidden = false;
    document.body.style.overflow = 'hidden';
}

function closeAdminProfileModal(): void {
    const modal = document.getElementById('profileModal');
    if (!modal) return;
    modal.hidden = true;
    document.body.style.overflow = '';
}

function renderAdminNav(): void {
    const navAuth = document.getElementById('navAuth');
    if (!navAuth || !currentUser) return;

    navAuth.innerHTML = `
        <div class="nav-actions">
            <button class="nav-bell" id="navBell" type="button" aria-label="Notifications">
                <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path>
                    <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path>
                </svg>
                <span class="nav-bell-badge" id="navBellBadge" hidden>0</span>
            </button>
            <div class="user-menu" id="userMenu">
                <button class="user-menu-trigger" type="button" aria-expanded="false" aria-controls="userMenuPanel" aria-label="Account menu for ${escapeHtml(currentUser.fullName)}">
                    <span class="user-avatar">${renderAvatar(currentUser)}</span>
                    <span class="user-meta">
                        <span class="user-name">${escapeHtml(currentUser.fullName)}</span>
                        <span class="user-role">Administrator</span>
                    </span>
                    <svg class="user-menu-chevron" xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <polyline points="6 9 12 15 18 9"></polyline>
                    </svg>
                </button>
                <div class="dropdown-menu" id="userMenuPanel">
                    <div class="dropdown-header">
                        <strong>${escapeHtml(currentUser.fullName)}</strong>
                        <span>${escapeHtml(currentUser.email)}</span>
                        <span class="role-chip">Administrator</span>
                    </div>
                    <button type="button" data-open-profile class="dropdown-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                            <circle cx="12" cy="8" r="5"></circle>
                            <path d="M20 21a8 8 0 0 0-16 0"></path>
                        </svg>
                        Profile
                    </button>
                    <a href="messages.html" class="dropdown-item dashboard">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                        </svg>
                        Messages
                    </a>
                    <div class="dropdown-sep"></div>
                    <button type="button" data-signout class="dropdown-item danger">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
                            <polyline points="16 17 21 12 16 7"></polyline>
                            <line x1="21" y1="12" x2="9" y2="12"></line>
                        </svg>
                        Logout
                    </button>
                </div>
            </div>
        </div>
    `;

    document.getElementById('navBell')?.addEventListener('click', (e) => {
        e.stopPropagation();
        window.location.href = 'notifications.html';
    });

    const userMenu = document.getElementById('userMenu');
    const trigger = userMenu?.querySelector('.user-menu-trigger') as HTMLButtonElement | null;
    trigger?.addEventListener('click', (e) => {
        e.stopPropagation();
        userMenu!.classList.toggle('active');
        trigger.setAttribute('aria-expanded', String(userMenu!.classList.contains('active')));
    });

    navAuth.querySelector('[data-open-profile]')?.addEventListener('click', (e) => {
        e.stopPropagation();
        userMenu?.classList.remove('active');
        trigger?.setAttribute('aria-expanded', 'false');
        openAdminProfileModal();
    });

    navAuth.querySelector('[data-signout]')?.addEventListener('click', async () => {
        await signOut();
        window.location.href = 'index.html';
    });

    attachMsgBadge();
}

function closeUserMenu(): void {
    const userMenu = document.getElementById('userMenu');
    if (!userMenu || !userMenu.classList.contains('active')) return;
    userMenu.classList.remove('active');
    userMenu.querySelector('.user-menu-trigger')?.setAttribute('aria-expanded', 'false');
}

function bindUI(): void {
    document.getElementById('refreshBtn')?.addEventListener('click', () => {
        showToast('List refreshed.', 'info');
    });

    document.getElementById('testMatchBtn')?.addEventListener('click', handleRunAiMatch);
    document.getElementById('bnProfileBtn')?.addEventListener('click', openAdminProfileModal);

    document.getElementById('notifySend')?.addEventListener('click', handleSendNotification);
    document.getElementById('notifyMessage')?.addEventListener('input', updateCharCounter);

    document.getElementById('approveBtn')?.addEventListener('click', handleApprove);
    document.getElementById('rejectBtn')?.addEventListener('click', handleReject);

    inquiryReplyForm?.addEventListener('submit', (e) => {
        e.preventDefault();
        handleSendAdminReply();
    });

    const searchInput = document.getElementById('tableSearch') as HTMLInputElement | null;
    searchInput?.addEventListener('input', () => renderTable());

    const statusFilter = document.getElementById('statusFilter') as HTMLSelectElement | null;
    statusFilter?.addEventListener('change', () => renderTable());

    document.querySelectorAll<HTMLElement>('[data-close]').forEach(btn => {
        btn.addEventListener('click', () => {
            const modal = btn.closest('.modal') as HTMLElement | null;
            if (modal) {
                modal.hidden = true;
                document.body.style.overflow = '';
            }
        });
    });

    document.querySelectorAll<HTMLElement>('.modal').forEach(modal => {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                modal.hidden = true;
                document.body.style.overflow = '';
            }
        });
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            const menuEl = document.getElementById('userMenu');
            if (menuEl?.classList.contains('active')) {
                closeUserMenu();
                menuEl.querySelector<HTMLElement>('.user-menu-trigger')?.focus();
            }
            document.querySelectorAll<HTMLElement>('.modal:not([hidden])').forEach(m => {
                m.hidden = true;
            });
            document.body.style.overflow = '';
            closeImageModal();
        }
    });

    const imageModal = document.getElementById('imageModal');
    if (imageModal) {
        imageModal.addEventListener('click', (e) => {
            if (e.target === imageModal) closeImageModal();
        });
        imageModal.querySelector('.image-modal-close')?.addEventListener('click', closeImageModal);
    }

    document.addEventListener('click', () => closeUserMenu());
}

async function initializeAdmin(): Promise<void> {
    try {
        const profile = await getCurrentUser();

        if (!profile) {
            window.location.href = 'index.html';
            return;
        }

        if (profile.role !== 'admin') {
            window.location.href = 'index.html';
            return;
        }

        currentUser = profile;
        renderAdminNav();
        createAdminProfileModal();
        bindUI();

        notifUnsubscribe = watchNotifications(currentUser.uid, (notifs) => {
            updateBellBadge(notifs);
        });

        msgUnreadUnsub = watchUnreadMessages(currentUser.uid, (count) => {
            userMsgUnread = count;
            refreshMsgBadge();
        });

        adminMsgsUnsubscribe = watchAllAdminMessages((msgs) => {
            allAdminMessages = msgs;
            allAdminThreads = buildAdminThreads(msgs);
            renderInquiryList();

            adminMsgUnread = msgs.filter(m => m.senderRole === 'user' && !m.read).length;
            refreshMsgBadge();
        });

        watchItems(async items => {
            allItems = items;

            const uids = [...new Set(items.map(i => i.userId))];
            const claimUids = allClaims.map(c => c.userId);
            const allUids = [...new Set([...uids, ...claimUids])];

            try {
                userCache = await getUsersByIds(allUids);
            } catch (err) {
                console.error('User cache failed:', err);
            }

            renderStats();
            renderTable();
            renderClaims();
            await loadMatchesData();
        });

        watchClaims(async claims => {
            allClaims = claims;

            const uids = claims.map(c => c.userId);
            if (uids.length > 0) {
                try {
                    const users = await getUsersByIds(uids);
                    users.forEach((v, k) => userCache.set(k, v));
                } catch (err) {
                    console.error('Claim user cache failed:', err);
                }
            }

            renderClaims();
        });
    } catch (err) {
        console.error('[admin] Error:', err);
        window.location.href = 'index.html';
    }
}

injectMsgBadgeStyles();
initializeAdmin();