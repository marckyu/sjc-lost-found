import { API_URL, getSessionUser, getToken, onSessionChange } from './api';

/**
 * One shared WebSocket to the API. The server announces "something changed in <collection>";
 * the db.ts watchers then refetch what they show (same pattern PocketBase realtime used).
 */

export interface RealtimeEvent {
    collection: string;
    action: string;
    /** null = "reconnected, you may have missed events: refetch everything" */
    record: Record<string, any> | null;
}

type Handler = (event: RealtimeEvent) => void;

const handlers = new Map<string, Set<Handler>>();
let socket: WebSocket | null = null;
let retry = 0;
let retryTimer: number | undefined;
let heartbeat: number | undefined;
let hasConnectedBefore = false;

function wsUrl(token: string): string {
    return `${API_URL.replace(/^http/, 'ws')}/api/ws?token=${encodeURIComponent(token)}`;
}

function dispatch(event: RealtimeEvent): void {
    handlers.get(event.collection)?.forEach(h => {
        try {
            h(event);
        } catch (err) {
            console.error('Realtime handler failed:', err);
        }
    });
}

function resyncAll(): void {
    for (const collection of handlers.keys()) {
        dispatch({ collection, action: 'resync', record: null });
    }
}

function stopHeartbeat(): void {
    if (heartbeat !== undefined) {
        window.clearInterval(heartbeat);
        heartbeat = undefined;
    }
}

function closeSocket(): void {
    stopHeartbeat();
    if (retryTimer !== undefined) {
        window.clearTimeout(retryTimer);
        retryTimer = undefined;
    }
    if (socket) {
        const s = socket;
        socket = null;
        s.onclose = null;
        s.close();
    }
}

function scheduleReconnect(): void {
    if (retryTimer !== undefined || handlers.size === 0 || !getToken()) return;
    const delay = Math.min(30_000, 1000 * 2 ** retry);
    retry += 1;
    retryTimer = window.setTimeout(() => {
        retryTimer = undefined;
        connect();
    }, delay);
}

function connect(): void {
    const token = getToken();
    if (!token || handlers.size === 0) return;
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) return;

    let ws: WebSocket;
    try {
        ws = new WebSocket(wsUrl(token));
    } catch (err) {
        console.error('WebSocket failed to start:', err);
        scheduleReconnect();
        return;
    }
    socket = ws;

    ws.onopen = () => {
        retry = 0;
        stopHeartbeat();
        heartbeat = window.setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) ws.send('ping');
        }, 25_000);
        if (hasConnectedBefore) resyncAll();
        hasConnectedBefore = true;
    };

    ws.onmessage = (e) => {
        if (e.data === 'pong') return;
        try {
            dispatch(JSON.parse(e.data) as RealtimeEvent);
        } catch {
            /* ignore malformed frames */
        }
    };

    ws.onclose = () => {
        stopHeartbeat();
        if (socket === ws) socket = null;
        scheduleReconnect();
    };

    ws.onerror = () => ws.close();
}

/** Listen for changes to one collection. Returns an unsubscribe function. */
export function subscribe(collection: string, handler: Handler): () => void {
    let set = handlers.get(collection);
    if (!set) {
        set = new Set();
        handlers.set(collection, set);
    }
    set.add(handler);
    connect();

    return () => {
        const current = handlers.get(collection);
        if (!current) return;
        current.delete(handler);
        if (current.size === 0) handlers.delete(collection);
        if (handlers.size === 0) closeSocket();
    };
}

// Sign in / out (or another tab doing so): reconnect as the right user.
// A token refresh for the same user keeps the existing socket.
let lastUid: string | null = getSessionUser()?.id ?? null;
onSessionChange(() => {
    const uid = getSessionUser()?.id ?? null;
    if (uid === lastUid) return;
    lastUid = uid;
    closeSocket();
    retry = 0;
    hasConnectedBefore = false;
    connect();
});
