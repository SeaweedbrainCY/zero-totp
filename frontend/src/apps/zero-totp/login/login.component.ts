import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { TranslateService } from '@ngx-translate/core';
import { LoginFn, SharedLoginComponent } from 'src/shared/Component/login/login.component';
import { ToastService } from 'src/shared/Services/Toast/toast.service';
import { UserService } from 'src/shared/Services/User/user.service';
import { ZeroTotpInstanceSelectorComponent } from '../zero-totp-instance-selector/zero-totp-instance-selector.component';

@Component({
  selector: 'app-login',
  imports: [SharedLoginComponent, ZeroTotpInstanceSelectorComponent],
  templateUrl: './login.component.html',
  styleUrl: './login.component.css',
})
export class LoginComponent {
  //DI
  userService = inject(UserService)
  route = inject(ActivatedRoute)
  router = inject(Router)
  toast = inject(ToastService)
  translate = inject(TranslateService)
  // signals
  is_login_in_progress = signal (false)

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

      this.toast.success(this.translate.instant("login.success"))
      this.router.navigate(["/vault"], { relativeTo: this.route.root });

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


}
