import { createClient } from '@supabase/supabase-js';
import { NextResponse, type NextRequest } from 'next/server';

export const API_PREFIX = '/api/';

function refuse(status: number, detail: string) {
  return NextResponse.json({ detail }, { status, headers: { 'WWW-Authenticate': 'Bearer' } });
}

/**
 * Sends /api/* to the API on Modal, which accepts only requests that carry the Modal proxy token. The
 * token lives on this server, and it is added only to requests from a signed-in person, so a request
 * from anyone else is refused here and never wakes the API (docs/deployment.md, "How the API is protected").
 */
export async function proxyApi(request: NextRequest): Promise<NextResponse> {
  const upstream = process.env.API_UPSTREAM_URL;
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!upstream || !supabaseUrl || !supabaseKey) return refuse(503, 'The API is not configured');

  const match = /^Bearer (\S+)$/.exec(request.headers.get('authorization') ?? '');
  if (!match) return refuse(401, 'Invalid or missing token');
  const supabase = createClient(supabaseUrl, supabaseKey, {
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
  try {
    const { data, error } = await supabase.auth.getClaims(match[1]);
    if (error || !data?.claims) return refuse(401, 'Invalid or missing token');
  } catch {
    // getClaims throws, rather than returning an error, on a token that isn't a JWT at all.
    return refuse(401, 'Invalid or missing token');
  }

  const target = new URL(upstream);
  target.pathname = `${target.pathname.replace(/\/$/, '')}/${request.nextUrl.pathname.slice(API_PREFIX.length)}`;
  target.search = request.nextUrl.search;

  const headers = new Headers(request.headers);
  // The site's own cookies are no business of the API's.
  headers.delete('cookie');
  const tokenId = process.env.MODAL_PROXY_TOKEN_ID;
  const tokenSecret = process.env.MODAL_PROXY_TOKEN_SECRET;
  if (tokenId && tokenSecret) {
    headers.set('Modal-Key', tokenId);
    headers.set('Modal-Secret', tokenSecret);
  }
  return NextResponse.rewrite(target, { request: { headers } });
}
