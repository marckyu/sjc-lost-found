import { api } from './api';
import { matchFromApi } from './db';
import type { Item, Match } from './types';

export interface MatchRun {
    /** Every match over the threshold for this run (new and already known). */
    matches: Match[];
    /** How many pairs scored over the threshold. */
    found: number;
    /** How many of them were new (only new matches notify the owners). */
    created: number;
}

/**
 * Asks the server to run AI matching. All the scoring, image comparison, saving, notifications
 * and emails now happen in the FastAPI backend (backend/app/services.py). Admin only.
 */
export async function runMatching(triggerItem?: Item): Promise<MatchRun> {
    const res = await api.post<{ matches: any[]; found: number; created: number }>('/matches/run', {
        body: { itemId: triggerItem?.id ?? null }
    });

    return {
        matches: (res.matches ?? []).map(matchFromApi),
        found: res.found ?? 0,
        created: res.created ?? 0
    };
}
