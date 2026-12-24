import { Injectable, WritableSignal, signal } from '@angular/core';
import { LocalVaultV1Service } from '../upload-vault/LocalVaultv1Service.service';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { ApiService } from '../API/api.service';

import { Crypto } from '../../Crypto/crypto';
import { TranslateService } from '@ngx-translate/core';
import { Buffer } from 'buffer';
import { TOTPEntry } from 'src/shared/models/totp-entry';
import { firstValueFrom } from 'rxjs';


export interface getZKEKeyResult {
  derivedKeySalt: string;
  zkeKey: CryptoKey;
}


export enum CommonError {
  UserNeedToLoginAgain = "Please login again.",
  UnknownServerResponse = "Unknown Server Response"
}

export interface LoginResult {
  successful: boolean;
  isUserVerified: boolean;
  sessionToken: string | undefined;
  refreshToken: string | undefined;
}

@Injectable({ providedIn: 'root' })
export class UserService {



  public id: WritableSignal<number | null> = signal(null);
  public email: WritableSignal<string | null> = signal(null);
  public zke_key: WritableSignal<CryptoKey | null> = signal(null);
  public derivedKeySalt: WritableSignal<string | null> = signal(null);
  public vault: WritableSignal<Map<string, TOTPEntry>> = signal(new Map<string, TOTPEntry>());
  public passphraseSalt: WritableSignal<string | null> = signal(null);
  public isVaultLocal: WritableSignal<boolean> = signal(false);
  public local_vault_service: WritableSignal<LocalVaultV1Service | null> = signal(null);
  public googleDriveSync: WritableSignal<boolean | null> = signal(null);
  public vault_tags: WritableSignal<string[]> = signal([]);
  public isEmailVerified:  WritableSignal<boolean | null> = signal(null);

  public is_vault_in_memory: boolean = false;

  constructor(
    private http: HttpClient,
    private crypto: Crypto,
    private translate: TranslateService,
    private apiService: ApiService
  ) {
  }

  refresh_user_id(): Promise<Boolean> {
    return new Promise((resolve, reject) => {
      this.http.get(this.apiService.baseURL + '/api/v1/whoami', { withCredentials: true, observe: 'response' }).subscribe({
        next: (response) => {
          if (response.status === 200) {
            const userData = response.body as { id: number, email: string, username: string, isEmailVerified: boolean };
            this.id.set(userData.id);
            this.email.set(userData.email);
            this.isEmailVerified.set(userData.isEmailVerified)
            localStorage.setItem("email", userData.email);
            resolve(true);
          } else {
            console.error('Failed to fetch user data:', response.status);
            resolve(false);
          }
        },
        error: (error) => {
          console.error('Error fetching user data:', error);
          reject(false);
        }
      });
    });
  }

  // Check if the vault is loaded and can be decrypted. If not, the user will have to import a local one or provide their passphrase to decrypt it
  isVaultLoadedAndDecryptable(): boolean {
    return this.isVaultLocal() && this.zke_key != null
  }

  isUserLoggedIn(): boolean {
    if (this.id() != null) {
      return true
    }
    this.refresh_user_id().then(() => {
      return true
    }, (error) => {
      return false
    })
    return false
  }

  clear() {
    this.id.set(null);
    this.email.set(null);
    this.zke_key.set(null);
    this.derivedKeySalt.set(null);
    this.vault.set(new Map<string, TOTPEntry>());
    this.passphraseSalt.set(null);
    this.isVaultLocal.set(false);
    this.local_vault_service.set(null);
    this.googleDriveSync.set(null);
    this.vault_tags.set([]);
    this.isEmailVerified.set(null);
    localStorage.removeItem("email");
    this.is_vault_in_memory = false
  }

  clearVault() {
    this.vault.set(new Map<string, TOTPEntry>());
    this.zke_key.set(null);
    this.derivedKeySalt.set(null);
    this.passphraseSalt.set(null);
    this.isVaultLocal.set(false);

  }


  getUserEncryptedVault(): Promise<Array<Map<string, string>>> {
    return new Promise<Array<Map<string, string>>>((resolve, reject) => {
      this.http.get("/api/v1/all_secrets", { withCredentials: true, observe: 'response' }).subscribe({
        next: (response) => {
          const data = JSON.parse(JSON.stringify(response.body))
          let encrypted_secret_vault = new Array<Map<string, string>>();
          for (let secret of data.enc_secrets) {
            let secret_map = new Map<string, string>();
            secret_map.set("uuid", secret.uuid);
            secret_map.set("enc_secret", secret.enc_secret);
            encrypted_secret_vault.push(secret_map);
          }
          resolve(encrypted_secret_vault)
        },
        error: (error) => {
          if (error.status == 404) {
            resolve(new Array<Map<string, string>>());
          } else {
            let errorMessage = "";
            if (error.error.message != null) {
              errorMessage = error.error.message;
            } else if (error.error.detail != null) {
              errorMessage = error.error.detail;
            }
            if (error.status == 0) {
              errorMessage = "vault.error.server_unreachable"
            }
            reject(errorMessage)
          }
          reject(error)
        }
      });
    });
  }

  decryptZKEKey(zke_key_encrypted: string, derivedKey: CryptoKey, isVaultLocal: Boolean = false): Promise<CryptoKey> {
    return new Promise((resolve, reject) => {
      this.crypto.decrypt(zke_key_encrypted, derivedKey).then(zke_key_b64 => {
        if (zke_key_b64 != null) {
          const zke_key_raw = Buffer.from(zke_key_b64!, 'base64');

          window.crypto.subtle.importKey(
            "raw",
            zke_key_raw,
            "AES-GCM",
            true,
            ["encrypt", "decrypt"]
          ).then((zke_key) => {
            resolve(zke_key);
          }, (error) => {
            this.translate.get("login.errors.import_vault.key_dec").subscribe((translation) => {
              reject(translation + " " + error);
            });
          });;
        } else {
            this.translate.get("login.errors.import_vault.wrong_passphrase").subscribe((translation) => {
              reject(translation);
            });
        }
      });
    });
  }

  derivePassphrase(derivedKeySalt: string, passphrase: string): Promise<CryptoKey> {
    return new Promise((resolve, reject) => {
      if (derivedKeySalt != null) {
        this.crypto.deriveKey(derivedKeySalt, passphrase).then(key => {
          resolve(key);
        });
      } else {
        reject("Impossible to retrieve enough data to decrypt your vault");
      }
    });
  }


  // Returns derivedKeySalt and decrypted zke key
  getUserZKEKey(passphrase: string): Promise<getZKEKeyResult> {
    return new Promise<getZKEKeyResult>((resolve, reject) => {
      this.http.get("/api/v1/user/derived-key-salt", { withCredentials: true, observe: 'response' }).subscribe({
        next: (response) => {
          if (response.status === 200) {
            const derived_key_salt_req_data = response.body as { derived_key_salt: string };
            const derived_key_salt = derived_key_salt_req_data.derived_key_salt
            this.http.get("/api/v1/zke_encrypted_key", { withCredentials: true, observe: 'response' }).subscribe({
              next: (response) => {
                if (response.status === 200) {
                  const zke_req_data = response.body as { zke_encrypted_key: string };
                  const zke_encrypted_key = zke_req_data.zke_encrypted_key;
                  this.derivePassphrase(derived_key_salt, passphrase).then((derivedKey) => {
                    this.decryptZKEKey(zke_encrypted_key, derivedKey).then((zke_key) => {
                      resolve({
                        derivedKeySalt: derived_key_salt,
                        zkeKey: zke_key
                      })
                    }, (error) => {
                      reject("generic_errors.invalid_creds");
                    });
                  }, (error) => {
                    this.translate.get("vault.error.unlock").subscribe((translation: string) => {
                      reject(translation + " " + "U5");
                    });
                  });

                } else {
                  this.translate.get("vault.error.unlock").subscribe((translation: string) => {
                    reject(translation + " " + "U3-" + response.status);
                  });
                }

              }, error: (error) => {
                this.translate.get("vault.error.unlock").subscribe((translation: string) => {
                  reject(translation + " " + "U4");
                });

              }
            });
          } else {
            this.translate.get("vault.error.unlock").subscribe((translation: string) => {
              reject(translation + " " + "U1-" + response.status);
            });
          }
        }, error: (error) => {
          this.translate.get("vault.error.unlock").subscribe((translation: string) => {
            reject(translation + " " + "U2");
          });
        }
      })
    });
  }

  // Triggered to update the vault_tags list
  updateVaultTagsList() {
    let tags: string[] = []
    for (const properties of this.vault().values()) {
      for (const tag of properties.tags) {
        if (!tags.includes(tag)) {
          tags.push(tag)
        }
      }
    }
    this.vault_tags.set(tags)
  }

  // During login phase, the user's password is pre-hashed before being sent in the login request.
  // This pre-hash rely on a salt returned by the API.
  // Promise the user's hashed passphrase or reject with an error. Error can be a CommonError or a generic textual error.
  getUserPreHashedPassphrase(passphrase: string, userEmail: string): Promise<string> {
    return new Promise<string>((resolve, reject) => {
      this.http.get("/api/v1/login/specs?username=" + encodeURIComponent(userEmail), { withCredentials: true, observe: 'response' }).subscribe({
        next: (response) => {
          try {
            const data = JSON.parse(JSON.stringify(response.body))
            const salt = data.passphrase_salt as string
            this.crypto.hashPassphrase(passphrase, salt).then(hashed => {
              if (hashed != null) {
                resolve(hashed)
              } else {
                this.translate.get("login.errors.no_connection").subscribe((translation) => {
                  reject(translation)
                })
              }
            });
          } catch {
            this.translate.get("login.errors.hashing").subscribe((translation) => {
              reject(translation)
            })
          }
        }, error: error => {
          if (error.status == 429) {
            const ban_time = error.error?.ban_time || "few";
            this.translate.get("login.errors.rate_limited", { time: String(ban_time) }).subscribe((translation) => {
              reject(translation)
            });
          } else {
            // Surface the API's own error message (e.g. {"message": "Bad request"} on a 400) when available
            const serverMessage = error.error?.message ?? error.error?.detail
            if (serverMessage) {
              reject(serverMessage)
            } else {
              this.translate.get("login.errors.no_connection").subscribe((translation) => {
                reject(translation)
              });
            }
          }
        }
      });
    })
  }

  // Login the user
  // Returns if the user
  public async login(userEmail: string, passphrase: string):Promise<LoginResult> {
    const hashedPassphrase = await this.getUserPreHashedPassphrase(passphrase, userEmail) // throws
    const data = {
      email: userEmail,
      password: hashedPassphrase
    }
    try {
      const response = await firstValueFrom(this.http.post<{ id: number | undefined, isVerified: boolean, username: string | undefined, derivedKeySalt: string | undefined, role: string | undefined, isGoogleDriveSync: boolean | undefined, session_token: string | undefined, refresh_token: string | undefined }>(this.apiService.baseURL + "/api/v1/login", data, { withCredentials: true, observe: 'response' }))
        try {
          this.id.set(response.body!.id!);
          this.email.set(this.email());
          this.isEmailVerified.set(response.body!.isVerified);
          if (!response.body!.isVerified) {
            const result:LoginResult = {
              successful: true,
              isUserVerified: false,
              refreshToken: response.body!.refresh_token,
              sessionToken: response.body!.session_token
            }
            return result
          }

          this.derivedKeySalt.set(response.body!.derivedKeySalt!);


          this.googleDriveSync.set(response.body!.isGoogleDriveSync!);
          const derivedKey = await this.derivePassphrase(this.derivedKeySalt()!, passphrase)
          const getZKEResult = await this.getUserZKEKey(passphrase)
          this.zke_key.set(getZKEResult.zkeKey)
          this.derivedKeySalt.set(getZKEResult.derivedKeySalt)
          const result:LoginResult = {
            successful: true,
            isUserVerified: true,
            refreshToken: response.body!.refresh_token,
            sessionToken: response.body!.session_token
          }
          return result
        } catch (e) {
          console.log(e);
          throw new Error(CommonError.UnknownServerResponse)
        }

      } catch (error) {
      console.log(error);
      if (!(error instanceof HttpErrorResponse)) {
        throw new Error(this.translate.instant("generic_errors.error"));
      }
        console.log(error)
        if (error.status == 429) {
          const ban_time = error.error.ban_time || "few";
          throw new Error(this.translate.instant("login.errors.rate_limited", { time: String(ban_time) }))
        } else if (error.error.message == "blocked") {
          throw new Error(this.translate.instant("login.errors.account_blocked"))
        } else if (error.error.message == "generic_errors.invalid_creds") {
          throw new Error(this.translate.instant(error.error.message))
        } else {
          throw new Error(this.translate.instant("generic_errors.error"));
        }
      }
  }
}
