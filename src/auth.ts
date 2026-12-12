import {
    api,
    clearSession,
    getSessionUser,
    getToken,
    onSessionChange,
    setSession,
    thumb,
    updateSessionUser,
    type SessionUser
} from './api';
import type { User, AuthResult } from './types';

const PHINMAED_REGEX = /^[a-zA-Z0-9._%+-]+@phinmaed\.com$/;

export function isValidPhinmaEdEmail(email: string): boolean {
    return PHINMAED_REGEX.test(email);
}

export interface AuthUser {
    uid: string;
}

function toDate(value?: string | null): Date | null {
    if (!value) return null;
    const d = new Date(value.replace(' ', 'T'));
    return isNaN(d.getTime()) ? null : d;
}

function toUser(rec: SessionUser): User {
    return {
        uid: rec.id,
        fullName: rec.fullname || String(rec.email).split('@')[0],
        email: rec.email,
        role: rec.role === 'admin' ? 'admin' : 'user',
        avatar: rec.avatar ? thumb(rec.avatar, '100x100') : '',
        createdAt: toDate(rec.createdAt) ?? new Date()
    };
}

let refreshOnce: Promise<void> | null = null;

/** Renews the token and re-reads the profile once per page load. */
function refreshSession(): Promise<void> {
    if (!getToken()) return Promise.resolve();
    if (!refreshOnce) {
        refreshOnce = api
            .post<{ token: string; user: SessionUser }>('/auth/refresh')
            .then(res => setSession(res.token, res.user))
            .catch((err: any) => {
                // 401 already clears the session inside api.ts
                if ([401, 403, 404].includes(err?.status)) clearSession();
            });
    }
    return refreshOnce;
}

/** Re-reads the signed-in user's profile (e.g. after changing the avatar). */
export async function reloadSessionUser(): Promise<void> {
    if (!getToken()) return;
    const user = await api.get<SessionUser>('/auth/me');
    updateSessionUser(user);
}

function apiErrorMessage(err: any, fallback: string): string {
    if (err?.status === 0) {
        return 'Cannot reach the server. Make sure the API is running.';
    }
    return err?.response?.message || err?.response?.error || fallback;
}

/**
 * STEP 1 ng sign up: i-validate ang form at magpadala ng OTP sa PHINMAEd email.
 * Hindi pa ito gumagawa ng account.
 */
export async function requestSignUpOtp(
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string
): Promise<AuthResult> {
    if (!fullName || !email || !password || !confirmPassword) {
        return { success: false, message: 'Please fill in all fields.' };
    }
    if (!isValidPhinmaEdEmail(email)) {
        return { success: false, message: 'Please use your PHINMAEd email.' };
    }
    if (password.length < 6) {
        return { success: false, message: 'Password must be at least 6 characters.' };
    }
    if (password !== confirmPassword) {
        return { success: false, message: 'Passwords do not match.' };
    }

    try {
        await api.post('/auth/signup/request-otp', {
            body: { fullName, email: email.trim().toLowerCase() }
        });

        return { success: true, message: 'Verification code sent to your PHINMAEd email!' };
    } catch (err: any) {
        console.error('SIGNUP OTP REQUEST ERROR:', err?.status, err?.response ?? err);
        return {
            success: false,
            message: apiErrorMessage(err, 'Could not send the code. Please try again.')
        };
    }
}

/**
 * STEP 2 ng sign up: i-verify ang OTP. Kapag tama, ang backend na ang gagawa ng account.
 */
export async function completeSignUp(
    fullName: string,
    email: string,
    password: string,
    otp: string
): Promise<AuthResult> {
    if (!/^\d{6}$/.test(otp)) {
        return { success: false, message: 'Enter the 6-digit code.' };
    }

    try {
        const res: any = await api.post('/auth/signup/verify', {
            body: { fullName, email: email.trim().toLowerCase(), password, otp }
        });

        return {
            success: true,
            message: 'Account created successfully!',
            user: {
                uid: res?.id ?? '',
                fullName,
                email,
                role: 'user',
                avatar: '',
                createdAt: new Date()
            }
        };
    } catch (err: any) {
        console.error('SIGNUP VERIFY ERROR:', err?.status, err?.response ?? err);
        return {
            success: false,
            message: apiErrorMessage(err, 'Invalid or expired code. Please try again.')
        };
    }
}

export async function signIn(email: string, password: string): Promise<AuthResult> {
    if (!email || !password) {
        return { success: false, message: 'Please enter email and password.' };
    }

    try {
        const res = await api.post<{ token: string; user: SessionUser }>('/auth/login', {
            body: { email: email.trim(), password }
        });
        refreshOnce = Promise.resolve();
        setSession(res.token, res.user);

        return {
            success: true,
            message: 'Sign in successful!',
            user: toUser(res.user)
        };
    } catch (err: any) {
        console.error('SIGNIN ERROR:', err?.status, err?.response ?? err);

        let msg = 'Invalid email or password.';

        if (err?.status === 0) {
            msg = 'Cannot reach the server. Make sure the API is running.';
        } else if (err?.status === 429) {
            msg = 'Too many attempts. Try again later.';
        } else if (err?.status && err.status !== 400) {
            msg = `Error: ${err.status}`;
        }

        return { success: false, message: msg };
    }
}

export async function signOut(): Promise<void> {
    clearSession();
}

export function onAuthChange(callback: (user: AuthUser | null) => void): () => void {
    let lastUid: string | null | undefined;

    return onSessionChange(() => {
        const uid = getSessionUser()?.id ?? null;
        if (uid === lastUid) return;
        lastUid = uid;
        callback(uid ? { uid } : null);
    }, true);
}

export async function getCurrentUser(): Promise<User | null> {
    await refreshSession();
    const rec = getSessionUser();
    return rec ? toUser(rec) : null;
}

export async function getUserProfile(uid: string): Promise<User | null> {
    const user = await getCurrentUser();
    return user && user.uid === uid ? user : null;
}
