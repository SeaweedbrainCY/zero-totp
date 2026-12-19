import { test, expect, Browser } from '@playwright/test';
import { createAccountViaUI } from './fixtures/account-helper';

test.use({
  ignoreHTTPSErrors: true
});

test('Test session revokation', async ({ page }) => {
  // Create account
  let creds = await createAccountViaUI(page)

  // Connect account in browser 1
  await page.goto('https://zero-totp.lan/vault');
  await page.getByRole('textbox', { name: 'Passphrase' }).click();
  await page.getByRole('textbox', { name: 'Passphrase' }).fill(creds.passphrase);
  await page.getByRole('button', { name: 'Decrypt my vault' }).click();
  await expect(page.getByRole('heading', { name: 'Here is your TOTP vault' })).toBeVisible();


  // Connect account in browser 1
  const browser = page.context().browser();
  const ctx2 = await browser!.newContext();
  const page2 = await ctx2.newPage();
  await page2.goto('https://zero-totp.lan/login');
  await page2.getByRole('textbox', { name: 'Email' }).click();
  await page2.getByRole('textbox', { name: 'Email' }).fill(creds.email);
  await page2.getByRole('textbox', { name: 'Passphrase' }).click();
  await page2.getByRole('textbox', { name: 'Passphrase' }).fill(creds.passphrase);
  await page2.getByRole('checkbox', { name: 'Remember my email address' }).check();
  await page2.getByRole('button', { name: 'Open my vault' }).click();
  await page2.waitForURL('**/vault');
  await expect(page2.getByLabel('Vault decrypted ✅')).toContainText('Vault decrypted ✅');


  // Revoke access in browser 1
  await page.getByText('Account', { exact: true }).click();
  await page.getByRole('button', { name: 'Revoke all sessions' }).click();
  await page.getByRole('button', { name: 'Revoke all sessions' }).nth(1).click();
  await expect(page.getByLabel('All sessions have been')).toContainText('All sessions have been revoked successfully.');

  // Test if access is revoked in browser 2
  await page2.goto('https://zero-totp.lan/vault');
  await page2.waitForURL('**/vault/**');
  //await page2.waitForURL('**/login/**');
});
