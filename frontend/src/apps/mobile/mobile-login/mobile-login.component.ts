import { Component, inject, signal } from '@angular/core';
import { LoginFn, SharedLoginComponent } from 'src/shared/Component/login/login.component';
import { MobileZeroTotpTenantSelectorComponent } from '../mobile-zero-totp-tenant-selector/mobile-zero-totp-tenant-selector.component';
import { CapacitorPersistentStorageService } from '../services/Capacitor/persistentStorage/capacitor-persistent-storage.service';
import { ProtectedKeychainStorageService } from '../services/Capacitor/ProtectedKeychainStorage/protected-keychain-storage.service';
import { UserService } from 'src/shared/Services/User/user.service';
import { ActivatedRoute, Router } from '@angular/router';
import { ToastService } from 'src/shared/Services/Toast/toast.service';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { AuthServiceService, AuthToken } from '../services/AuthService/auth-service.service';
import { ApiService } from 'src/shared/Services/API/api.service';
import { faFingerprint, faShieldHalved } from '@fortawesome/free-solid-svg-icons';
import { FaIconComponent } from '@fortawesome/angular-fontawesome';
import { NgClass } from '@angular/common';

@Component({
  selector: 'app-mobile-login',
  imports: [
    SharedLoginComponent,
    MobileZeroTotpTenantSelectorComponent,
    TranslatePipe,
    FaIconComponent,
    NgClass],
  templateUrl: './mobile-login.component.html',
  styleUrl: './mobile-login.component.css',
})
export class MobileLoginComponent {
  //DI
  persistentStorage = inject(CapacitorPersistentStorageService)
  secureProtectedStorage = inject(ProtectedKeychainStorageService)
  userService = inject(UserService)
  route = inject(ActivatedRoute)
  router = inject(Router)
  toast = inject(ToastService)
  translate = inject(TranslateService)
  authService = inject(AuthServiceService)
  apiService = inject(ApiService)

  // fa icon
  faFingerprint = faFingerprint
  faShieldHalved = faShieldHalved


  // signals
  biometric_protection_preference_modal_is_active = signal (false)
  biometric_protection_preference_modal_buttons_are_active = signal(true)
  is_login_in_progress = signal(false)

  // Arrow function so `this` stays bound when passed to <app-shared-login [loginFn]>
  login: LoginFn = async (userEmail, passphrase, remember_email, is_oauth_flow) => {
    this.is_login_in_progress.set(true)
    try {
      const loginResult = await this.userService.login(userEmail, passphrase)
      if (!loginResult.successful) {
        this.toast.error(this.translate.instant("generic_errors.invalid_creds"))
        return
      }
      if (!loginResult.isUserVerified) {
          this.router.navigate(["/emailVerification"], { relativeTo: this.route.root });
          return
      }
      // successful + verified
      if (loginResult.sessionToken != undefined && loginResult.refreshToken != undefined) {
        const domain = new URL(this.apiService.baseURL).host
        if (domain == undefined) {
          console.log(this.apiService.baseURL + " gives an undefined host")
        } else {

          const authToken: AuthToken = {
            domain,
            session_token: loginResult.sessionToken,
            refresh_token: loginResult.refreshToken,
          }
          this.authService.setToken(authToken).catch((error) => {
            console.log("Failed to save auth token:", error)
          });
        }
      }
      if (is_oauth_flow) {
        this.router.navigate(["/oauth/synchronize"], { relativeTo: this.route.root });
        return
      }

      if (remember_email) {
        localStorage.setItem("r_email", userEmail);
      } else {
        localStorage.removeItem("r_email");
      }
      this.toast.clear();

      const isBiometricsProtectionEnabled = await this.persistentStorage.isBiometricsProtectionEnabled(this.userService.id()!)
      switch (isBiometricsProtectionEnabled) {
            case null:
              this.biometric_protection_preference_modal_is_active.set(true)
              break
            case true:
              this.secureProtectedStorage.storeZKEKey(this.userService.zke_key()!)
              this.toast.success(this.translate.instant("login.success"))
              this.router.navigate(["/vault"], { relativeTo: this.route.root });
              break;
            default:
              this.toast.success(this.translate.instant("login.success"))
              this.router.navigate(["/vault"], { relativeTo: this.route.root });
              break;
      }

    } catch (error) {
      const message = error instanceof Error
            ? error.message
            : typeof error === 'string'
              ? error
              : this.translate.instant('generic_errors.error')
          this.toast.error(message)
    } finally {
      this.is_login_in_progress.set(false)
    }
  }

  mobileUseBiometrics() {
    this.biometric_protection_preference_modal_buttons_are_active.set(false)
    this.persistentStorage.setBriometricProtection(this.userService.id()!, true).then(() => {
      this.secureProtectedStorage.storeZKEKey(this.userService.zke_key()!).then(() => {
        this.biometric_protection_preference_modal_buttons_are_active.set(true)
        this.biometric_protection_preference_modal_is_active.set(false)
        this.toast.success(this.translate.instant("login.success"))
        this.router.navigate(["/vault"], { relativeTo: this.route.root });
      })
    })
  }

  mobileDontUseBiometrics() {
    this.biometric_protection_preference_modal_buttons_are_active.set(false)
    this.persistentStorage.setBriometricProtection(this.userService.id()!, false).then(() => {
      this.biometric_protection_preference_modal_buttons_are_active.set(true)
      this.biometric_protection_preference_modal_is_active.set(false)
      this.toast.success(this.translate.instant("login.success"))
      this.router.navigate(["/vault"], { relativeTo: this.route.root });
    })
  }
}
