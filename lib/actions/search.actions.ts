'use server';

import { searchStocks as search } from '@/lib/actions/finnhub.actions';

// The one Finnhub call the browser may make; searchStocks itself requires a session and checks its input
export async function searchStocks(query?: string) {
    return search(query);
}
