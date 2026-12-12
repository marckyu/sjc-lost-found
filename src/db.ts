import { api, getToken, thumb } from './api';
import { subscribe } from './realtime';
import type {
    Item, ItemStatus, ItemCategory, Notification, Claim, ClaimStatus,
    Conversation, Message, AdminMessage, AdminMessageRole, AdminThread, Match
} from './types';

/**
 * Data layer. Same exports the pages already use, now backed by the FastAPI server.
 * The server decides who a record belongs to (from the login token), so user ids / names /
 * emails that older callers still pass in are ignored.
 */

function toDate(value?: string | null): Date | null {
    if (!value) return null;
    const d = new Date(value.replace(' ', 'T'));
    return isNaN(d.getTime()) ? null : d;
}

type RealtimeRecord = Record<string, any>;

/** Loads once, then reloads whenever the server reports a relevant change. */
function createWatcher<T>(
    fetcher: () => Promise<T>,
    callback: (value: T) => void,
    collections: string | string[],
    label: string,
    accept: (record: RealtimeRecord) => boolean = () => true,
    pollWhenSignedOut = false
): () => void {
    let stopped = false;

    const load = async () => {
        try {
            const value = await fetcher();
            if (!stopped) callback(value);
        } catch (err) {
            console.error(`Failed to load ${label}:`, err);
        }
    };

    load();

    const unsubs = (Array.isArray(collections) ? collections : [collections]).map(collection =>
        subscribe(collection, event => {
            if (!event.record || accept(event.record)) load();
        })
    );

    // Guests have no realtime socket, so keep their item list fresh with a slow poll.
    let timer: number | undefined;
    if (pollWhenSignedOut) {
        timer = window.setInterval(() => {
            if (!getToken()) load();
        }, 30_000);
    }

    return () => {
        stopped = true;
        unsubs.forEach(unsub => unsub());
        if (timer !== undefined) window.clearInterval(timer);
    };
}

// ===========================================================================
// Items
// ===========================================================================
function itemFromApi(r: any): Item {
    return {
        id: r.id,
        userId: r.userId,
        userName: r.userName,
        userEmail: r.userEmail,
        itemName: r.itemName,
        category: r.category as ItemCategory,
        location: r.location,
        description: r.description,
        status: r.status as ItemStatus,
        date: toDate(r.date),
        verified: r.verified ?? false,
        recovered: r.recovered ?? false,
        recoveredAt: toDate(r.recoveredAt),
        recoveredBy: r.recoveredBy ?? null,
        returnedAt: toDate(r.returnedAt),
        imageUrls: r.imageUrls ?? [],
        fullImageUrls: r.fullImageUrls ?? [],
        createdAt: toDate(r.createdAt) ?? new Date(),
        verifiedAt: toDate(r.verifiedAt)
    };
}

export async function getAllItems(): Promise<Item[]> {
    const rows = await api.get<any[]>('/items');
    return rows.map(itemFromApi);
}

export function watchItems(callback: (items: Item[]) => void): () => void {
    return createWatcher(getAllItems, callback, 'items', 'items', () => true, true);
}

interface CreateItemInput {
    // userId / userName / userEmail are accepted for older callers but ignored: the server
    // always files the report under the signed-in user.
    userId?: string;
    userName?: string;
    userEmail?: string;
    itemName: string;
    category: ItemCategory;
    location: string;
    description: string;
    status: ItemStatus;
    date: string;
    files: File[];
}

export async function createItem(input: CreateItemInput): Promise<string> {
    const form = new FormData();
    form.append('itemName', input.itemName);
    form.append('category', input.category);
    form.append('location', input.location);
    form.append('description', input.description);
    form.append('status', input.status);
    form.append('date', new Date(input.date).toISOString());
    for (const file of input.files) {
        form.append('images', file);
    }

    const res = await api.post<{ id: string }>('/items', { form });
    return res.id;
}

/** Verifies the report. The server also runs AI matching, notifies the reporter and opens the thread. */
export async function verifyItem(itemId: string): Promise<{ matchesFound: number }> {
    const res = await api.post<{ matchesFound: number }>(`/items/${encodeURIComponent(itemId)}/verify`);
    return { matchesFound: res.matchesFound ?? 0 };
}

/** Marks the item recovered. The server also notifies the reporter and opens the thread. */
export async function markAsRecovered(itemId: string, _adminId?: string): Promise<void> {
    await api.post(`/items/${encodeURIComponent(itemId)}/recover`);
}

// ===========================================================================
// Notifications
// ===========================================================================
function notificationFromApi(r: any): Notification {
    return {
        id: String(r.id),
        userId: String(r.userId),
        itemId: String(r.itemId ?? ''),
        message: String(r.message),
        read: Boolean(r.read),
        createdAt: toDate(r.createdAt) ?? new Date()
    };
}

/** Admin only: send a custom notification to a user. */
export async function sendNotification(
    userId: string,
    itemId: string,
    message: string
): Promise<void> {
    await api.post('/notifications', { body: { userId, itemId, message } });
}

export async function getNotifications(_uid?: string): Promise<Notification[]> {
    const rows = await api.get<any[]>('/notifications');
    return rows.map(notificationFromApi);
}

export async function getUnreadCount(_uid?: string): Promise<number> {
    const res = await api.get<{ count: number }>('/notifications/unread-count');
    return res.count;
}

export function watchNotifications(uid: string, callback: (notifs: Notification[]) => void): () => void {
    return createWatcher(
        () => getNotifications(uid),
        callback,
        'notifications',
        'notifications',
        record => String(record.userId) === uid
    );
}

export async function markAsRead(notifId: string): Promise<void> {
    await api.patch(`/notifications/${encodeURIComponent(notifId)}/read`);
}

export async function markAllAsRead(_uid?: string): Promise<void> {
    await api.post('/notifications/read-all');
}

export async function deleteNotification(notifId: string): Promise<void> {
    await api.delete(`/notifications/${encodeURIComponent(notifId)}`);
}

// ===========================================================================
// Claims
// ===========================================================================
function claimFromApi(r: any): Claim {
    return {
        id: String(r.id),
        itemId: String(r.itemId),
        itemName: String(r.itemName || ''),
        userId: String(r.userId),
        userName: String(r.userName),
        userEmail: String(r.userEmail),
        contactNumber: String(r.contactNumber || ''),
        proof: String(r.proof || ''),
        status: (r.status as ClaimStatus) || 'pending',
        adminNote: r.adminNote ? String(r.adminNote) : null,
        reviewedBy: r.reviewedBy ? String(r.reviewedBy) : null,
        reviewedAt: toDate(r.reviewedAt),
        createdAt: toDate(r.createdAt) ?? new Date()
    };
}

interface CreateClaimInput {
    itemId: string;
    // The rest is accepted for older callers; the server fills in the claimant itself.
    itemName?: string;
    userId?: string;
    userName?: string;
    userEmail?: string;
    contactNumber: string;
    proof: string;
}

export async function createClaim(input: CreateClaimInput): Promise<string> {
    const res = await api.post<{ id: string }>('/claims', {
        body: {
            itemId: input.itemId,
            contactNumber: input.contactNumber,
            proof: input.proof
        }
    });
    return res.id;
}

export async function getClaimsByUser(_uid?: string): Promise<Claim[]> {
    const rows = await api.get<any[]>('/claims/mine');
    return rows.map(claimFromApi);
}

export async function getAllClaims(): Promise<Claim[]> {
    const rows = await api.get<any[]>('/claims');
    return rows.map(claimFromApi);
}

export function watchClaims(callback: (claims: Claim[]) => void): () => void {
    return createWatcher(getAllClaims, callback, 'claims', 'claims');
}

/** Approving also notifies the claimant, marks the item recovered and opens a conversation. */
export async function approveClaim(claimId: string, _adminId?: string, adminNote: string = ''): Promise<void> {
    await api.post(`/claims/${encodeURIComponent(claimId)}/approve`, { body: { adminNote } });
}

/** Rejecting also notifies the claimant. */
export async function rejectClaim(claimId: string, _adminId?: string, adminNote: string = ''): Promise<void> {
    await api.post(`/claims/${encodeURIComponent(claimId)}/reject`, { body: { adminNote } });
}

// ===========================================================================
// Conversations & messages
// ===========================================================================
function conversationFromApi(r: any): Conversation {
    return {
        id: String(r.id),
        itemId: String(r.itemId),
        itemName: String(r.itemName || ''),
        user1Id: String(r.user1Id),
        user1Name: String(r.user1Name),
        user2Id: String(r.user2Id),
        user2Name: String(r.user2Name),
        lastMessage: r.lastMessage ? String(r.lastMessage) : null,
        lastMessageAt: toDate(r.lastMessageAt),
        createdAt: toDate(r.createdAt) ?? new Date(),
        hiddenFor: Array.isArray(r.hiddenFor) ? r.hiddenFor.map(String) : []
    };
}

function messageFromApi(r: any): Message {
    return {
        id: String(r.id),
        conversationId: String(r.conversationId),
        senderId: String(r.senderId),
        senderName: String(r.senderName),
        receiverId: String(r.receiverId),
        text: String(r.text || ''),
        read: Boolean(r.read),
        createdAt: toDate(r.createdAt) ?? new Date()
    };
}

export async function getUserConversations(_uid?: string): Promise<Conversation[]> {
    const rows = await api.get<any[]>('/conversations');
    return rows.map(conversationFromApi);
}

export function watchUserConversations(uid: string, callback: (convs: Conversation[]) => void): () => void {
    return createWatcher(
        () => getUserConversations(uid),
        callback,
        'conversations',
        'conversations',
        record => String(record.user1Id) === uid || String(record.user2Id) === uid
    );
}

export async function getConversationById(id: string): Promise<Conversation | null> {
    try {
        const row = await api.get<any>(`/conversations/${encodeURIComponent(id)}`);
        return conversationFromApi(row);
    } catch {
        return null;
    }
}

/** Hides the chat for this user. When both people hid it, the server deletes it. */
export async function hideConversationForUser(convId: string, _uid?: string): Promise<void> {
    await api.post(`/conversations/${encodeURIComponent(convId)}/hide`);
}

export async function unhideConversationForUser(convId: string, _uid?: string): Promise<void> {
    await api.post(`/conversations/${encodeURIComponent(convId)}/unhide`);
}

export async function getMessages(conversationId: string): Promise<Message[]> {
    const rows = await api.get<any[]>(`/conversations/${encodeURIComponent(conversationId)}/messages`);
    return rows.map(messageFromApi);
}

export function watchMessages(conversationId: string, callback: (msgs: Message[]) => void): () => void {
    return createWatcher(
        () => getMessages(conversationId),
        callback,
        'messages',
        'messages',
        record => String(record.conversationId) === conversationId
    );
}

interface SendMessageInput {
    conversationId: string;
    // Sender is taken from the login token; the receiver is the other person in the chat.
    senderId?: string;
    senderName?: string;
    receiverId?: string;
    text: string;
}

export async function sendMessage(input: SendMessageInput): Promise<string> {
    const res = await api.post<any>(
        `/conversations/${encodeURIComponent(input.conversationId)}/messages`,
        { body: { text: input.text } }
    );
    return String(res.id);
}

export async function markConversationAsRead(conversationId: string, _uid?: string): Promise<void> {
    await api.post(`/conversations/${encodeURIComponent(conversationId)}/read`);
}

export async function getUnreadMessageCount(_uid?: string): Promise<number> {
    try {
        const res = await api.get<{ count: number }>('/messages/unread-count');
        return res.count;
    } catch {
        return 0;
    }
}

export function watchUnreadMessages(uid: string, callback: (count: number) => void): () => void {
    return createWatcher(
        () => getUnreadMessageCount(uid),
        callback,
        'messages',
        'unread messages',
        record => String(record.receiverId) === uid || String(record.senderId) === uid
    );
}

// ===========================================================================
// Admin <-> user inquiries
// ===========================================================================
function adminMessageFromApi(r: any): AdminMessage {
    return {
        id: String(r.id),
        userId: String(r.userId),
        userName: String(r.userName || ''),
        userEmail: String(r.userEmail || ''),
        itemId: String(r.itemId),
        itemName: String(r.itemName || ''),
        senderRole: (r.senderRole as AdminMessageRole) || 'user',
        text: String(r.text || ''),
        read: Boolean(r.read),
        createdAt: toDate(r.createdAt) ?? new Date()
    };
}

interface SendAdminMessageInput {
    // For a user this is their own id; an admin passes the id of the user they are writing to.
    userId: string;
    userName?: string;
    userEmail?: string;
    itemId: string;
    itemName?: string;
    senderRole: AdminMessageRole;
    text: string;
}

export async function sendAdminMessage(input: SendAdminMessageInput): Promise<string> {
    const res = await api.post<{ id: string }>('/admin-messages', {
        body: {
            itemId: input.itemId,
            text: input.text,
            userId: input.senderRole === 'admin' ? input.userId : undefined
        }
    });
    return res.id;
}

/** Signed-in user: their own messages. */
export async function getAdminMessagesForUser(_uid?: string): Promise<AdminMessage[]> {
    const rows = await api.get<any[]>('/admin-messages');
    return rows.map(adminMessageFromApi);
}

export async function getAdminMessagesForThread(uid: string, itemId: string): Promise<AdminMessage[]> {
    const rows = await api.get<any[]>(`/admin-messages/threads/${encodeURIComponent(itemId)}`, {
        userId: uid
    });
    return rows.map(adminMessageFromApi);
}

/** Admin only: every inquiry, newest first. */
export async function getAllAdminMessages(): Promise<AdminMessage[]> {
    const rows = await api.get<any[]>('/admin-messages');
    return rows.map(adminMessageFromApi);
}

export function watchAdminMessagesForUser(uid: string, callback: (msgs: AdminMessage[]) => void): () => void {
    return createWatcher(
        () => getAdminMessagesForUser(uid),
        callback,
        'admin_messages',
        'admin messages',
        record => String(record.userId) === uid
    );
}

export function watchAdminMessagesForThread(
    uid: string,
    itemId: string,
    callback: (msgs: AdminMessage[]) => void
): () => void {
    return createWatcher(
        () => getAdminMessagesForThread(uid, itemId),
        callback,
        'admin_messages',
        'admin thread',
        record => String(record.userId) === uid && String(record.itemId) === itemId
    );
}

export function watchAllAdminMessages(callback: (msgs: AdminMessage[]) => void): () => void {
    return createWatcher(getAllAdminMessages, callback, 'admin_messages', 'admin messages');
}

export async function markAdminThreadAsRead(uid: string, itemId: string, _forRole?: AdminMessageRole): Promise<void> {
    await api.post(`/admin-messages/threads/${encodeURIComponent(itemId)}/read?userId=${encodeURIComponent(uid)}`);
}

export function buildAdminThreads(messages: AdminMessage[]): AdminThread[] {
    const map = new Map<string, AdminThread>();

    for (const m of messages) {
        const key = `${m.userId}::${m.itemId}`;
        const existing = map.get(key);

        if (!existing) {
            map.set(key, {
                userId: m.userId,
                userName: m.userName,
                userEmail: m.userEmail,
                itemId: m.itemId,
                itemName: m.itemName,
                lastMessage: m.text,
                lastMessageAt: m.createdAt,
                lastSenderRole: m.senderRole,
                unreadCount: m.senderRole === 'user' && !m.read ? 1 : 0,
                totalCount: 1
            });
        } else {
            existing.totalCount += 1;
            if (m.senderRole === 'user' && !m.read) {
                existing.unreadCount += 1;
            }
            if (m.createdAt > existing.lastMessageAt) {
                existing.lastMessage = m.text;
                existing.lastMessageAt = m.createdAt;
                existing.lastSenderRole = m.senderRole;
            }
        }
    }

    return Array.from(map.values()).sort(
        (a, b) => b.lastMessageAt.getTime() - a.lastMessageAt.getTime()
    );
}

export function buildUserAdminThreads(messages: AdminMessage[]): AdminThread[] {
    const map = new Map<string, AdminThread>();

    for (const m of messages) {
        const key = m.itemId;
        const existing = map.get(key);

        if (!existing) {
            map.set(key, {
                userId: m.userId,
                userName: m.userName,
                userEmail: m.userEmail,
                itemId: m.itemId,
                itemName: m.itemName,
                lastMessage: m.text,
                lastMessageAt: m.createdAt,
                lastSenderRole: m.senderRole,
                unreadCount: m.senderRole === 'admin' && !m.read ? 1 : 0,
                totalCount: 1
            });
        } else {
            existing.totalCount += 1;
            if (m.senderRole === 'admin' && !m.read) {
                existing.unreadCount += 1;
            }
            if (m.createdAt > existing.lastMessageAt) {
                existing.lastMessage = m.text;
                existing.lastMessageAt = m.createdAt;
                existing.lastSenderRole = m.senderRole;
            }
        }
    }

    return Array.from(map.values()).sort(
        (a, b) => b.lastMessageAt.getTime() - a.lastMessageAt.getTime()
    );
}

// ===========================================================================
// AI matches
// ===========================================================================
export function matchFromApi(r: any): Match {
    return {
        id: String(r.id),
        lostItemId: String(r.lostItemId),
        foundItemId: String(r.foundItemId),
        confidenceScore: Number(r.confidenceScore) || 0,
        matchReason: String(r.matchReason || ''),
        status: (r.status as Match['status']) || 'pending',
        notifiedAt: toDate(r.notifiedAt),
        createdAt: toDate(r.createdAt) ?? new Date()
    };
}

/** Admin: all matches. User: only matches involving their own reports (the server filters). */
export async function getAllMatches(): Promise<Match[]> {
    const rows = await api.get<any[]>('/matches');
    return rows.map(matchFromApi);
}

/** Confirms the match. The server also opens the chat between the two owners. */
export async function confirmMatch(matchId: string): Promise<{ conversationId: string | null }> {
    const res = await api.post<{ conversationId: string | null }>(
        `/matches/${encodeURIComponent(matchId)}/confirm`
    );
    return { conversationId: res.conversationId ?? null };
}

export async function rejectMatch(matchId: string): Promise<void> {
    await api.post(`/matches/${encodeURIComponent(matchId)}/reject`);
}

/** "Item Returned": closes both reports and the match in one step. */
export async function returnMatch(matchId: string): Promise<void> {
    await api.post(`/matches/${encodeURIComponent(matchId)}/return`);
}

// ===========================================================================
// Users
// ===========================================================================
export async function updateUserAvatar(_uid: string, file: File): Promise<string> {
    const form = new FormData();
    form.append('avatar', file);
    const res = await api.put<{ id: string }>('/users/me/avatar', { form });
    return res.id;
}

export async function removeUserAvatar(): Promise<void> {
    await api.delete('/users/me/avatar');
}

export async function getUserById(uid: string): Promise<{ fullname: string; avatar: string } | null> {
    try {
        const rec = await api.get<{ fullname: string; avatar: string }>(`/users/${encodeURIComponent(uid)}`);
        return { fullname: rec.fullname, avatar: rec.avatar ? thumb(rec.avatar, '80x80') : '' };
    } catch {
        return null;
    }
}

export async function getUsersByIds(
    uids: string[]
): Promise<Map<string, { fullname: string; avatar: string }>> {
    const map = new Map<string, { fullname: string; avatar: string }>();
    const unique = [...new Set(uids)].filter(Boolean);
    if (unique.length === 0 || !getToken()) return map;

    try {
        // The server accepts up to 100 ids per request.
        for (let i = 0; i < unique.length; i += 100) {
            const chunk = unique.slice(i, i + 100);
            const rows = await api.get<{ id: string; fullname: string; avatar: string }[]>('/users', {
                ids: chunk.join(',')
            });
            for (const rec of rows) {
                map.set(rec.id, {
                    fullname: rec.fullname,
                    avatar: rec.avatar ? thumb(rec.avatar, '80x80') : ''
                });
            }
        }
    } catch (err) {
        console.error('Failed to load users:', err);
    }

    return map;
}
