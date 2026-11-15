import { Component, OnInit, signal, ChangeDetectionStrategy, input } from '@angular/core';
import { faEnvelope, faLock, faCheck, faXmark, faFlagCheckered, faCloudArrowUp, faBriefcaseMedical, faEye, faEyeSlash, faKey, faCircleNotch, faCircleQuestion, faPen, faShieldHalved, faGlobe, faLink, faCircleInfo, faArrowRight, faFingerprint } from '@fortawesome/free-solid-svg-icons';
import { HttpClient } from '@angular/common/http';
import { environment } from 'src/environments/environment';
import { Router, ActivatedRoute } from '@angular/router';
import { UserService } from '../../Services/User/user.service';
import { Crypto } from '../../Crypto/crypto';
import { AuthServiceService, AuthToken } from '../../../apps/zero-totp/services/AuthService/auth-service.service';
import { LocalVaultV1Service, UploadVaultStatus } from '../../Services/upload-vault/LocalVaultv1Service.service';
import { isDeviceMobile } from '../../Utils/utils';
import { VaultService } from '../../Services/VaultService/vault.service';
import { ApiService } from 'src/shared/Services/API/api.service';
import { ToastService } from '../../Services/Toast/toast.service';
import { TranslateService, TranslatePipe } from '@ngx-translate/core';
import { DisplayPreferencesService } from '../../Services/DisplayPreferences/display-preferences.service';
import { FormsModule } from '@angular/forms';
import { FaIconComponent } from '@fortawesome/angular-fontawesome';
import { NgClass } from '@angular/common';

export type LoginFn = (email: string, passphrase: string, remember_email: boolean, is_oauth_flow: boolean) => Promise<void>

@Component({
    selector: 'app-shared-login',
    templateUrl: './login.component.html',
    styleUrls: ['./login.component.css'],
    changeDetection: ChangeDetectionStrategy.OnPush,
    imports: [
        FormsModule,
        FaIconComponent,
        NgClass,
        TranslatePipe,
    ],
})
export class SharedLoginComponent implements OnInit {
  faEnvelope = faEnvelope;
  faLock = faLock;
  faArrowRight = faArrowRight;
  faFingerprint = faFingerprint;
  faCheck = faCheck;
  faCircleInfo = faCircleInfo;
  faLink = faLink;
  faShieldHalved = faShieldHalved;
  faGlobe = faGlobe;
  faCircleQuestion = faCircleQuestion;
  faXmark = faXmark;
  faCircleNotch = faCircleNotch;
  faKey = faKey;
  faFlagCheckered = faFlagCheckered;
  faCloudArrowUp = faCloudArrowUp;
  faEye = faEye;
  faEyeSlash = faEyeSlash;
  faBriefcaseMedical = faBriefcaseMedical;
  faPen = faPen;
  environment = environment

  // Read in template — signals
  email = signal("");
  password = signal("");
  warning_message = signal("");
  warning_message_color = signal("is-warning");
  isPassphraseModalActive = signal(false);
  is_oauth_flow = signal(false);
  login_button = signal("login.open_button");
  isPassphraseVisible = signal(false);
  remember = signal(false);

  // Not read in template — plain properties
  hashedPassword: string = "";
  error_param: string | null = null;

  // Pass to html template
  protected isDeviceMobile = isDeviceMobile

  // from the parent
  is_login_in_progress = input(false)
  loginFn = input.required<LoginFn>()

  constructor(
    private http: HttpClient,
    private router: Router,
    private route: ActivatedRoute,
    private userService: UserService,
    private crypto: Crypto,
    private translate: TranslateService,
    private toast: ToastService,
    private vaultService: VaultService,
    private apiService: ApiService,
    private authService: AuthServiceService,
    public displayPreferences: DisplayPreferencesService
  ) {
  }


  ngOnInit() {
    if (this.userService.isUserLoggedIn()) {
      // If logged in redirect to /vault
      this.router.navigate(["/vault"], { relativeTo: this.route.root });
    }
    this.error_param = this.route.snapshot.paramMap.get('error_param')
    switch (this.error_param) {
      case null: {
        break;
      }
      case 'sessionKilled': {
        this.warning_message.set('login.errors.session_killed');
        this.email.set(this.userService.email() || "");
        this.userService.clear();
        break;
      }
      case 'sessionTimeout': {
        this.warning_message.set('login.errors.session_timeout');
        this.email.set(this.userService.email() || "");
        this.userService.clear();
        break;
      }

      case 'sessionEnd': {
        this.warning_message.set('login.errors.session_end');
        this.email.set(this.userService.email() || "");
        break;
      }
      case 'oauth': {
        this.warning_message.set('login.errors.oauth');
        this.email.set(this.userService.email() || "");
        this.warning_message_color.set("is-success");
        this.userService.clear();
        this.is_oauth_flow.set(true);
        this.login_button.set("login.authorize");
        this.get_user_email_oauth_flow();
        break;
      }
      case 'confirmPassphrase': {
        this.warning_message.set('login.errors.confirm_passphrase');
        this.email.set(this.userService.email() || "");
        this.warning_message_color.set("is-success");
        this.userService.clear();
        this.is_oauth_flow.set(true);
        break;
      }
    }
    if (localStorage.getItem("r_email") != null) {
      this.email.set(localStorage.getItem("r_email")!);
      this.remember.set(true);
    }
  }


  checkEmail(): boolean {
    const emailRegex = /\S+@\S+\.\S+/;
    if (!emailRegex.test(this.email())) {
      this.translate.get("login.errors.email").subscribe((translation) => {
        this.toast.error(translation);
      });
      return false;
    } else {
      return true;
    }
  }

  get_user_email_oauth_flow() {
    this.http.get(this.apiService.baseURL + "/api/v1/whoami", { withCredentials: true, observe: 'response' }).subscribe({
      next: (response) => {
        const data = JSON.parse(JSON.stringify(response.body))
        this.email.set(data.email);
      },
      error: (error) => {
        this.translate.get("login.errors.no_session").subscribe((translation) => {
          this.toast.error(translation);
          this.router.navigate(["/login/sessionEnd"], { relativeTo: this.route.root });
        });
      }
    });
  }

  async submitLogin() {
    if (this.email() == "" || this.password() == "") {
      this.translate.get("login.errors.empty").subscribe((translation) => {
        this.toast.error(translation);
      });
      return;
    }
    if (!this.checkEmail()) {
      return;
    }
    await this.loginFn()(this.email(), this.password(), this.remember(), this.is_oauth_flow())
  }


}
