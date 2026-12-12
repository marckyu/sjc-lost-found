/// <reference types="vite/client" />

/**
 * Tiny client for the FastAPI backend (replaces the PocketBase SDK).
 * - Keeps the JWT + signed-in user in localStorage
 * - Throws ApiError with .status and .response (the JSON body), so existing
 *   `err.status` / `err.response.message` checks keep working
 */

export const API_URL = (
    (import.meta.env.VITE_API_URL as string | undefined) ||
    `http://${window.location.hostname}:8000`
).replace(/\/+$/, '');

const TOKEN_KEY = 'sjc_token';
const USER_KEY = 'sjc_user';

// loca.lt tunnels show a reminder page unless this header is sent (demo setups).
const originalFetch = window.fetch.bind(window);
window.fetch = function (input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    let url = '';
    if (typeof input === 'string') url = input;
    else if (input instanceof URL) url = input.toString();
    else if (input instanceof Request) url = input.url;

    if (url.includes('loca.lt')) {
        init = init || {};
        const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
        headers.set('Bypass-Tunnel-Reminder', 'true');
        init.headers = headers;
    }
    return originalFetch(input, init);
};

export interface SessionUser {
    id: string;
    email: string;
    fullname: string;
    role: 'user' | 'admin';
    avatar: string;
    createdAt: string;
}

export class ApiError extends Error {
    status: number;
    response: any;

    constructor(status: number, response: any, message: string) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.response = response;
    }
}

// ---------------------------------------------------------------- session
const listeners = new Set<() => void>();

function notify(): void {
    listeners.forEach(cb => {
        try {
            cb();
        } catch (err) {
            console.error('Session listener failed:', err);
        }
    });
}

export function getToken(): string | null {
    try {
        return localStorage.getItem(TOKEN_KEY);
    } catch {
        return null;
    }
}

export function getSessionUser(): SessionUser | null {
    if (!getToken()) return null;
    try {
        const raw = localStorage.getItem(USER_KEY);
        return raw ? (JSON.parse(raw) as SessionUser) : null;
    } catch {
        return null;
    }
}

export function isSignedIn(): boolean {
    return getSessionUser() !== null;
}

export function setSession(token: string, user: SessionUser): void {
    try {
        localStorage.setItem(TOKEN_KEY, token);
        localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch (err) {
        console.error('Could not store session:', err);
    }
    notify();
}

export function updateSessionUser(user: SessionUser): void {
    try {
        localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch {
        /* ignore */
    }
    notify();
}

export function clearSession(): void {
    try {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
    } catch {
        /* ignore */
    }
    notify();
}

/** Calls cb whenever the signed-in user changes (also in other tabs). Returns an unsubscribe fn. */
export function onSessionChange(cb: () => void, fireNow = false): () => void {
    listeners.add(cb);
    if (fireNow) cb();
    return () => listeners.delete(cb);
}

window.addEventListener('storage', (e) => {
    if (e.key === TOKEN_KEY || e.key === USER_KEY) notify();
});

// ---------------------------------------------------------------- requests
type Query = Record<string, string | number | boolean | null | undefined>;

interface RequestOptions {
    query?: Query;
    body?: unknown;
    form?: FormData;
}

async function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
    const url = new URL(`${API_URL}/api${path}`);
    if (opts.query) {
        for (const [key, value] of Object.entries(opts.query)) {
            if (value !== undefined && value !== null && value !== '') {
                url.searchParams.set(key, String(value));
            }
        }
    }

    const headers: Record<string, string> = {};
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    let body: BodyInit | undefined;
    if (opts.form) {
        body = opts.form; // the browser sets the multipart boundary
    } else if (opts.body !== undefined) {
        headers['Content-Type'] = 'application/json';
        body = JSON.stringify(opts.body);
    }

    let res: Response;
    try {
        res = await fetch(url.toString(), { method, headers, body });
    } catch {
        throw new ApiError(0, {}, 'Network error');
    }

    let data: any = null;
    const text = await res.text();
    if (text) {
        try {
            data = JSON.parse(text);
        } catch {
            data = { message: text };
        }
    }

    if (!res.ok) {
        if (res.status === 401 && token) clearSession();
        const message = data?.message || data?.error || res.statusText || 'Request failed';
        throw new ApiError(res.status, data ?? {}, message);
    }

    return data as T;
}

export const api = {
    get: <T = any>(path: string, query?: Query) => request<T>('GET', path, { query }),
    post: <T = any>(path: string, opts: RequestOptions = {}) => request<T>('POST', path, opts),
    put: <T = any>(path: string, opts: RequestOptions = {}) => request<T>('PUT', path, opts),
    patch: <T = any>(path: string, opts: RequestOptions = {}) => request<T>('PATCH', path, opts),
    delete: <T = any>(path: string) => request<T>('DELETE', path)
};

/** Adds ?thumb=WxH to an image URL served by the API (PocketBase-style thumbnails). */
export function thumb(url: string | null | undefined, size: string): string {
    if (!url) return '';
    return `${url}${url.includes('?') ? '&' : '?'}thumb=${size}`;
}
