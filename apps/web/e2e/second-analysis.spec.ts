import { expect, test } from '@playwright/test';
import type { Analysis, ConsentStatus, Document, PlanInfo } from '@careerfit/shared';

import { accountsAvailable, createAccount, deleteAccount, type TestAccount } from './accounts';

const CONSENT: ConsentStatus = {
  version: 'test',
  accepted: true,
  acceptedAt: '2026-01-01T00:00:00Z',
  aiProcessing: 'self_hosted',
};

const PLAN: PlanInfo = {
  plan: 'pro',
  status: 'active',
  provider: null,
  cancelAtPeriodEnd: false,
  currentPeriodEnd: null,
  analysesUsed: 0,
  analysesLimit: null,
  limitResetsAt: '2030-01-01',
  purchasedReports: [],
  demo: false,
};

const RESUME: Document = {
  id: 'resume',
  type: 'resume',
  fileName: 'made-up-resume.pdf',
  url: null,
  status: 'ready',
  errorCode: null,
  errorMessage: null,
  extractionStatus: 'ready',
  extractionErrorCode: null,
  extractionErrorMessage: null,
  createdAt: '2026-01-01T00:00:00Z',
  keep: false,
  deleteAfter: null,
  fileDeletedAt: null,
};

/** A finished analysis whose "Other roles" tab offers one more job: Welders. */
function finished(id: string, role: string): Analysis {
  return {
    id,
    status: 'completed',
    stage: null,
    documentId: RESUME.id,
    role,
    region: 'CA',
    score: 50,
    errorCode: null,
    createdAt: '2026-01-01T00:00:00Z',
    completedAt: '2026-01-01T00:01:00Z',
    result: {
      score: 50,
      categories: [],
      notScored: [],
      requiredSkills: [],
      preferredSkills: [],
      salary: null,
      confidence: { level: 'low', reasons: [] },
      occupationCode: '00000',
      occupationName: `Result for ${role}`,
      region: 'CA',
      weightsUsed: 'test',
      asOf: '2026-01-01',
      marketLatestPosting: null,
      disclaimer: 'Made up for a test.',
      report: {
        gaps: [],
        actions: [],
        rewrites: [],
        alternativeRoles: [
          {
            occupationCode: '72106',
            occupationName: 'Welders',
            score: 40,
            fit: 'one_step',
            reason: 'Made up for a test.',
            salary: null,
            payComparedToTarget: null,
            mayNeedLicence: false,
          },
        ],
        plan: { thirtyDays: [], sixtyDays: [], ninetyDays: [], later: [] },
        notes: [],
      },
    },
  };
}

test.describe('a second analysis in the same tab', () => {
  // Signing in is real. The test answers the API's requests itself, so it needs no job data and no AI.
  test.skip(!accountsAvailable, 'no test Supabase project configured');

  let account: TestAccount;

  test.beforeAll(async () => {
    account = await createAccount();
  });

  test.afterAll(async () => {
    if (account) await deleteAccount(account.id);
  });

  test('the form is ready again and shows the job that was asked for', async ({ page }) => {
    const started: string[] = [];
    // The site's own pages start with the language (/en/analyses), so these paths are only the API's.
    await page.route(
      (url) => /^\/(account|analyses|documents)(\/|$)/.test(url.pathname),
      async (route) => {
        const { pathname } = new URL(route.request().url());
        const index = Number(/^\/analyses\/(\d+)$/.exec(pathname)?.[1] ?? NaN);
        if (pathname === '/account/consent') return route.fulfill({ json: CONSENT });
        if (pathname === '/account/plan') return route.fulfill({ json: PLAN });
        if (pathname === '/documents') return route.fulfill({ json: [RESUME] });
        if (pathname === '/analyses' && route.request().method() === 'POST') {
          started.push(route.request().postDataJSON().role);
          return route.fulfill({ json: { analysisId: String(started.length - 1) } });
        }
        if (pathname === '/analyses') return route.fulfill({ json: [] });
        if (started[index]) return route.fulfill({ json: finished(String(index), started[index]) });
        return route.fulfill({ status: 404, json: {} });
      },
    );

    await page.goto('/en/login');
    await page.getByLabel('Email').fill(account.email);
    await page.getByLabel('Password').fill(account.password);
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(page).toHaveURL(/\/en\/analyses/);

    const start = page.getByRole('button', { name: 'Check my match' });
    const job = page.getByRole('combobox', { name: 'Job you want' });

    await page.goto('/en/analyses/new?role=Bakers&code=63202');
    await start.dblclick();
    await expect(page.getByRole('heading', { name: 'Result for Bakers' })).toBeVisible();
    expect(started).toEqual(['Bakers']);

    // Next.js keeps the form's state after leaving it, so the button could come back stuck on "Starting…".
    await page.getByRole('link', { name: 'New analysis' }).click();
    await expect(start).toBeEnabled();

    // For the same reason, the form could show the earlier job instead of the one on the card.
    await page.goBack();
    await page.getByRole('tab', { name: 'Other roles' }).click();
    await page.getByRole('link', { name: 'Run a full analysis for Welders' }).click();
    await expect(job).toHaveText('Welders');
    await start.click();
    await expect(page.getByRole('heading', { name: 'Result for Welders' })).toBeVisible();
    expect(started).toEqual(['Bakers', 'Welders']);

    await page.goBack();
    await expect(job).toHaveText('Welders');
    await expect(start).toBeEnabled();
  });
});
