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


  // Update passphrase in browser 1
  await page.getByText('Account', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Passphrase', exact: true }).click();
  await page.getByRole('textbox', { name: 'Passphrase', exact: true }).fill(creds.passphrase);
  await page.getByRole('textbox', { name: 'New passphrase' }).click();
  await page.getByRole('textbox', { name: 'New passphrase' }).fill(creds.passphrase);
  await page.getByRole('textbox', { name: 'Confirm Passphrase' }).click();
  await page.getByRole('textbox', { name: 'Confirm Passphrase' }).fill(creds.passphrase);
  await page.getByRole('button', { name: 'Update' }).nth(2).click();
  await expect(page.locator('app-account')).toContainText('Be careful');
  await expect(page.locator('app-account')).toMatchAriaSnapshot(`
    - heading "Be careful" [level=1]
    - strong: "Changing your passphrase will :"
    - list:
      - listitem: Re-encrypt your current vault
      - listitem: Your old backup will still be encrypted with your former passphrase
      - listitem: Your Google Drive backup will be updated. If you have old backup, they will still be encrypted with your former passphrase. If your passphrase is not safe anymore you should delete them without delay
      - listitem: If you lose this new passphrase, it is impossible to recover it
      - listitem: If you change your passphrase for security reasons, securely delete your backup as soon as possible
    `);
  await page.getByRole('button', { name: 'I\'m sure' }).click();
  await expect(page.getByLabel('Your passphrase is updated !')).toContainText('Your passphrase is updated ! You can now log in with your new passphrase 🎉');


  // Test if access is revoked in browser 2
  await page2.goto('https://zero-totp.lan/vault');
  await page2.waitForURL('**/login/**');
});
