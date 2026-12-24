import { Routes } from '@angular/router';
import { HomeComponent } from './home/home.component';
import { SignupComponent } from './signup/signup.component';
import { LoginComponent } from './login/login.component';
import { VaultComponent } from '../../shared/Component/vault/vault.component';
import { EditTOTPComponent } from '../../shared/Component/edit-totp/edit-totp.component';
import { LogoutComponent } from './logout/logout.component';
import { AccountComponent } from '../../shared/Component/account/account.component';
import { PagenotfoundComponent } from '../../shared/Views/pagenotfound/pagenotfound.component';
import { QrcodeReaderComponent } from './qrcode-reader/qrcode-reader.component';
import { PrivacyPolicyComponent } from '../../shared/Component/privacy-policy/privacy-policy.component';
import { ChangelogComponent } from '../../shared/Views/changelog/changelog.component';
import { CallbackComponent } from '../../shared/Component/callback/callback.component';
import { OauthSyncComponent } from '../../shared/Component/oauth-sync/oauth-sync.component';
import { PreferencesComponent } from '../../shared/Component/preferences/preferences.component';
import { OpenSourceLibraryComponent } from '../../shared/Views/open-source-library/open-source-library.component';
import { EmailVerificationComponent } from '../../shared/Component/email-verification/email-verification.component';
import { ImportVaultComponent } from '../../shared/Component/import-vault/import-vault.component';
import { FaqComponent } from '../../shared/Component/faq/faq.component';
import { verifiedGuard } from './guards/verified.guard';
const needsVault = { requiresDecryptedVault: true };
const needsVerifiedEmail = [verifiedGuard];


export const routes: Routes = [
  { path: '', component: HomeComponent },
  { path: 'signup', component: SignupComponent },
  { path: 'login', component: LoginComponent },
  { path: 'login/:error_param', component: LoginComponent },
  { path: 'vault', component: VaultComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: 'vault/locked', component: VaultComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: 'vault/edit/:id', component: EditTOTPComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: 'vault/add', component: EditTOTPComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: 'qrcode', component: QrcodeReaderComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: "logout", component: LogoutComponent },
  { path: "lock", component: LogoutComponent },
  { path: "account", component: AccountComponent, data: needsVault },
  { path: "privacy", component: PrivacyPolicyComponent },
  { path: "changelog", component: ChangelogComponent },
  { path: "oauth/callback", component: CallbackComponent },
  { path: "oauth/synchronize", component: OauthSyncComponent },
  { path: "preferences", component: PreferencesComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: "opensource", component: OpenSourceLibraryComponent },
  { path: "emailVerification", component: EmailVerificationComponent },
  { path: "import/vault", component: ImportVaultComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: "import/vault/:type/:step", component: ImportVaultComponent, data: needsVault, canActivate: needsVerifiedEmail },
  { path: "faq", component: FaqComponent },
  { path: "faq/:id", component: FaqComponent },
  { path: '**', component: PagenotfoundComponent }
];
