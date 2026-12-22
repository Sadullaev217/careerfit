import type {
  HealthResponse,
  Document,
  DocumentAnalysis,
  MarketRequirements,
  TargetRole,
  Analysis,
  Me,
  PlanInfo,
  ConsentStatus,
  RoleSuggestion,
  CheckoutLink,
  TailoredRewrites,
  ProgressTrack,
} from '../types/index.js';

export type Language = 'en' | 'ru';

/** Prices shown before checkout. Stripe's checkout page shows the amount actually charged. */
export const PRICES = { proMonthly: 4.99, report: 2.99, currency: 'CAD' } as const;
import type { TargetRoleInput, PortfolioLinkInput } from '../schemas/index.js';

// Matches the API: the demo site passes uploads through Vercel, which takes at most 4.5 MB a request.
export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly body?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function apiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    const detail = (error.body as { detail?: { message?: unknown } } | undefined)?.detail;
    if (typeof detail?.message === 'string') return detail.message;
  }
  return fallback;
}

export function apiErrorCode(error: unknown): string | null {
  if (error instanceof ApiError) {
    const detail = (error.body as { detail?: { code?: unknown } } | undefined)?.detail;
    if (typeof detail?.code === 'string') return detail.code;
  }
  return null;
}

type GetToken = () => string | null | undefined | Promise<string | null | undefined>;

function parseBody(text: string): unknown {
  try {
    return text ? JSON.parse(text) : undefined;
  } catch {
    return text;
  }
}

export function createApiClient(baseUrl: string, getToken?: GetToken) {
  async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const token = await getToken?.();
    const res = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });

    const body = parseBody(await res.text());
    if (!res.ok) throw new ApiError(res.status, `API error ${res.status}: ${path}`, body);
    return body as T;
  }

  const post = <T>(path: string, data: unknown) =>
    request<T>(path, { method: 'POST', body: JSON.stringify(data) });

  // For files: the body is kept as bytes instead of being read as text.
  async function download(path: string): Promise<Blob> {
    const token = await getToken?.();
    const res = await fetch(`${baseUrl}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok)
      throw new ApiError(
        res.status,
        `API error ${res.status}: ${path}`,
        parseBody(await res.text()),
      );
    return res.blob();
  }

  // fetch can't report upload progress, and XMLHttpRequest works in browsers and React Native.
  async function upload<T>(
    path: string,
    form: FormData,
    onProgress?: (fraction: number) => void,
  ): Promise<T> {
    const token = await getToken?.();
    return new Promise<T>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${baseUrl}${path}`);
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(event.loaded / event.total);
      };
      xhr.onload = () => {
        const body = parseBody(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
        else reject(new ApiError(xhr.status, `API error ${xhr.status}: ${path}`, body));
      };
      xhr.onerror = () => reject(new ApiError(0, `Network error: ${path}`));
      xhr.send(form);
    });
  }

  return {
    health: {
      check: () => request<HealthResponse>('/health'),
    },
    account: {
      me: () => request<Me>('/me'),
      plan: () => request<PlanInfo>('/account/plan'),
      delete: () => request<void>('/account', { method: 'DELETE' }),
      /** names_provider tells the API that this app never calls an unknown provider our own server. */
      consent: () => request<ConsentStatus>('/account/consent?names_provider=true'),
      /** ApiError 409 "consent_outdated" if the version changed since it was shown. */
      acceptConsent: (version: string) => post<void>('/account/consent', { version }),
      withdrawConsent: () => request<void>('/account/consent', { method: 'DELETE' }),
      /** A zip of everything stored about the person, with their uploaded files. */
      exportData: () => download('/account/export'),
    },
    documents: {
      list: () => request<Document[]>('/documents'),
      upload: (form: FormData, onProgress?: (fraction: number) => void) =>
        upload<Document>('/documents', form, onProgress),
      addPortfolioLink: (data: PortfolioLinkInput) => post<Document>('/documents/portfolio', data),
      /** The demo's made-up resume, so a visitor can see a result without uploading their own. */
      addSample: () => post<Document>('/documents/sample', {}),
      delete: (id: string) => request<void>(`/documents/${id}`, { method: 'DELETE' }),
      /** Keeps the stored file past 90 days, or lets it be deleted then. */
      setKeep: (id: string, keep: boolean) =>
        request<Document>(`/documents/${id}`, { method: 'PATCH', body: JSON.stringify({ keep }) }),
      status: (id: string) => request<Document>(`/documents/${id}/status`),
      analysis: (id: string) => request<DocumentAnalysis>(`/documents/${id}/profile`),
    },
    market: {
      roles: (query: string, language: 'en' | 'ru' = 'en') =>
        request<RoleSuggestion[]>(
          `/market/roles?${new URLSearchParams({ q: query, language }).toString()}`,
        ),
      requirements: (role: string, region?: string, language: 'en' | 'ru' = 'en') => {
        const query = new URLSearchParams({ role, language, ...(region ? { region } : {}) });
        return request<MarketRequirements>(`/market/requirements?${query.toString()}`);
      },
    },
    targetRoles: {
      create: (data: TargetRoleInput) => post<TargetRole>('/target-roles', data),
      list: () => request<TargetRole[]>('/target-roles'),
    },
    analyses: {
      start: (data: {
        documentId: string;
        role: string;
        occupationCode?: string;
        region?: string;
        language?: 'en' | 'ru';
      }) => post<{ analysisId: string }>('/analyses', data),
      get: (id: string) => request<Analysis>(`/analyses/${id}`),
      list: () => request<Analysis[]>('/analyses'),
      /** Each job's score over time, on every plan. */
      progress: () => request<ProgressTrack[]>('/analyses/progress'),
      /** Saved tailored lines; `rewrites` is null if there are none yet. */
      tailored: (id: string) => request<TailoredRewrites>(`/analyses/${id}/tailored-rewrites`),
      /** Pro. Makes the tailored lines with the AI, which can take up to a minute. */
      tailor: (id: string) => post<TailoredRewrites>(`/analyses/${id}/tailored-rewrites`, {}),
      /** The bought detailed report. ApiError 402 "report_not_purchased" otherwise. */
      reportPdf: (id: string, language: Language = 'en') =>
        download(`/analyses/${id}/report.pdf?language=${language}`),
    },
    billing: {
      checkout: (
        data: { kind: 'pro' } | { kind: 'report'; analysisId: string },
        language: Language = 'en',
      ) => post<CheckoutLink>('/billing/checkout', { ...data, language }),
      portal: (language: Language = 'en') => post<CheckoutLink>('/billing/portal', { language }),
      /** Phones: after an App Store or Google Play purchase or restore, re-checks the plan with RevenueCat. */
      syncAppStore: () => post<void>('/billing/app-store/sync', {}),
      /** Phones: unlocks one result's report with a confirmed store purchase. */
      claimAppStoreReport: (data: { analysisId: string; transactionId: string }) =>
        post<void>('/billing/app-store/report', data),
    },
    notifications: {
      register: (data: { token: string; platform: 'ios' | 'android'; language?: 'en' | 'ru' }) =>
        request<void>('/push-tokens', { method: 'PUT', body: JSON.stringify(data) }),
      remove: (token: string) =>
        request<void>(`/push-tokens/${encodeURIComponent(token)}`, { method: 'DELETE' }),
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
