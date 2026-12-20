import { test as base } from '@playwright/test';
import { faker } from '@faker-js/faker';

type TestCredentials = {
  email: string;
  passphrase: string;
  username: string;
};

// Factory function to generate unique test data with faker
function generateUniqueCredentials(): TestCredentials {
  return {
    email: faker.internet.email({ firstName:faker.string.alphanumeric({length: 4, casing: "lower"}), lastName:"test" }),
    passphrase: faker.internet.password({ length: 16, prefix: "A12_" }),
    username: `Test-${faker.string.alphanumeric(8).toUpperCase()}`,
  };
}

// Helper function to create account via UI and return credentials
async function createAccountViaUI(page): Promise<TestCredentials> {
  const credentials = generateUniqueCredentials();

  // Navigate to signup page
  await page.goto('https://zero-totp.lan/signup');

  // Fill in unique data
  await page.getByRole('textbox', { name: 'Username' }).fill(credentials.username);
  await page.getByRole('textbox', { name: 'Email' }).fill(credentials.email);
  await page.getByRole('textbox', { name: 'Passphrase', exact: true }).fill(credentials.passphrase);
  await page.getByRole('textbox', { name: 'Confirm passphrase' }).fill(credentials.passphrase);
  await page.getByRole('checkbox', { name: 'I agree to the Privacy Policy' }).check();

  // Create account
  await page.getByRole('button', { name: 'Start my zero-trip' }).click();
  await page.getByRole('button', { name: 'My passphrase is strong' }).click();

  // Wait for vault to be unlocked
  await page.waitForURL('**/vault');


  // Return credentials for login
  return credentials;
}

// Export the helper for use in tests
export { createAccountViaUI, generateUniqueCredentials };
