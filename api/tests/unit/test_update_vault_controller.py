from app import app
from database.db import db 
from database.session_token_repo import SessionTokenRepo
import datetime as dt
from hashlib import sha256
import unittest
import controllers
from unittest.mock import patch
from zero_totp_db_model.model import (
    User,
    TOTP_secret,
    ZKE_encryption_key,
    Session as SessionModel,
    SessionToken as SessionTokenModel,
    RefreshToken as RefreshTokenModel,
)
from environment import conf
from uuid import uuid4
import json
from CryptoClasses import hash_func, refresh_token as refresh_token_helper
from Utils import utils

class TestUpdateVault(unittest.TestCase):

    def setUp(self):
        if conf.database.database_uri != "sqlite:///:memory:":
                raise Exception("Test must be run with in memory database")
        self.flask_application = app
        self.client = self.flask_application.test_client()
        self.endpoint = "/api/v1/update/vault"
        
        self.user_id = 1
        self.other_user_id = 2
        self.foreign_totp_id = str(uuid4())
        self.nb_totp = 10
        self.password =  hash_func.Bcrypt("HelloWorld!")
        user = User(id=self.user_id,username='user1', mail="user1@test.com", password=self.password.hashpw().decode('utf-8'), derivedKeySalt="AAA", isVerified = True, passphraseSalt = "AAA", createdAt="01/01/2001", isBlocked=False)
        other_user = User(id=self.other_user_id,username='user2', mail="user2@test.com", password=self.password.hashpw().decode('utf-8'), derivedKeySalt="AAA", isVerified = True, passphraseSalt = "AAA", createdAt="01/01/2001", isBlocked=False)

        self.totp_codes = []
        zke = ZKE_encryption_key(user_id=self.user_id, ZKE_key="zke_enc")


        with self.flask_application.app.app_context():
            db.create_all()
            db.session.add(user)
            db.session.add(other_user)
            db.session.add(zke)
            for i in range(self.nb_totp):
                id = str(uuid4())
                totp = TOTP_secret(uuid=id, user_id=self.user_id, secret_enc = f"enc_{i}")
                self.totp_codes.append({"uuid": id, "enc_secret":f"code_{i}-2" })
                db.session.add(totp)
            self.foreign_totp = TOTP_secret(uuid=self.foreign_totp_id, user_id=self.other_user_id, secret_enc = "enc")
            db.session.add(self.foreign_totp)
            db.session.commit()
            self.session_token, self.refresh_token = utils.generate_new_session(user=user, ip_address=None)

            
       

       

        self.payload = {
            "new_passphrase" : "new_passphrase", 
            "old_passphrase":self.password.password, 
            "enc_vault": self.totp_codes, 
            "zke_enc":"zke_enc", 
            "passphrase_salt": "pasphrase_salt", 
            "derived_key_salt":"derived_key_salt"}


    def tearDown(self):
         with self.flask_application.app.app_context():
            db.session.remove()
            db.drop_all()
            patch.stopall()
    
    
    
    def test_update_vault(self):
        with self.flask_application.app.app_context():
            self.client.cookies = {"session-token": self.session_token}
            response = self.client.put(self.endpoint, json=self.payload)
            self.assertEqual(response.status_code, 201)
            codes = db.session.query(TOTP_secret).filter_by(user_id=self.user_id).all()
            
            sent_vault_secret_by_uuid = {}
            for item in self.totp_codes:
                sent_vault_secret_by_uuid[item["uuid"]] = item["enc_secret"]

            for code in codes:
                self.assertEqual(code.secret_enc, sent_vault_secret_by_uuid[code.uuid])

            self.assertEqual(len(codes), len(self.totp_codes))
            user = db.session.query(User).filter_by(id=self.user_id).first()
            self.assertEqual(user.passphraseSalt, self.payload["passphrase_salt"])
            self.assertTrue(hash_func.Bcrypt(self.payload["new_passphrase"]).checkpw(user.password.decode('utf-8')))
            self.assertEqual(user.derivedKeySalt, self.payload["derived_key_salt"])
            zke = db.session.query(ZKE_encryption_key).filter_by(user_id=self.user_id).first()
            self.assertEqual(zke.ZKE_key, self.payload["zke_enc"])



    def test_update_vault_bad_args(self):
        self.client.cookies = {"session-token": self.session_token}
        for key in self.payload.keys():
            payload = self.payload.copy()
            payload.pop(key)
            response = self.client.put(self.endpoint, json=payload)
            self.assertEqual(response.status_code, 400)

        for key in self.payload.keys():
            payload = self.payload.copy()
            payload[key] = ""
            response = self.client.put(self.endpoint, json=payload)
            self.assertEqual(response.status_code, 400)
    

    def test_update_vault_wrong_passphrase(self):
        self.payload["old_passphrase"] = "wrong"
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"message": "Invalid passphrase"})


    def test_update_vault_passphrase_too_long(self):
        self.payload["new_passphrase"] = "a"*100
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual({"message": "passphrase too long. It must be <70 char"}, response.json())
    

    def test_update_vault_unknown_totp(self):
        self.totp_codes[0] = {"uuid": str(uuid4()), "enc_secret": "code"}
        self.payload["enc_vault"] = self.totp_codes
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"message": "Forbidden action. Zero-TOTP detected that you were updating object you don't have access to. The request is rejected."}, 403)

    def test_update_vault_of_another_user(self):
        self.totp_codes[0] = {"uuid": self.foreign_totp_id, "enc_secret": "code"}
        self.payload["enc_vault"] = self.totp_codes
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"message": "Forbidden action. Zero-TOTP detected that you were updating object you don't have access to. The request is rejected."}, 403)
    
    def test_update_vault_too_many_totp(self):
        self.totp_codes.append({"uuid": str(uuid4()), "enc_secret": "code"})
        self.payload["enc_vault"] = self.totp_codes
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"message": "To avoid the loss of your information, Zero-TOTP is rejecting this request because it has detected that you might lose data. Please contact quickly Zero-TOTP developers to fix issue."}, 400)
    
    def test_update_vault_too_few_totp(self):
        self.totp_codes.pop(0)
        self.payload["enc_vault"] = self.totp_codes
        self.client.cookies = {"session-token": self.session_token}
        response = self.client.put(self.endpoint, json=self.payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"message": "To avoid the loss of your information, Zero-TOTP is rejecting this request because it has detected that you might lose data. Please contact quickly Zero-TOTP developers to fix issue."}, 400)

    
    
    def test_update_vault_unverified_user(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).first()
            user.isVerified = False
            db.session.commit()
            self.client.cookies = {"session-token": self.session_token}
            response = self.client.put(self.endpoint, json=self.payload)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"], "Not verified")
            user = db.session.query(User).filter_by(id=self.user_id).first()
            user.isVerified = True
            db.session.commit()
    
    def test_update_vault_blocked_user(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).first()
            user.isBlocked = True
            db.session.commit()
            self.client.cookies = {"session-token": self.session_token}
            response = self.client.put(self.endpoint, json=self.payload)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"], "User is blocked")
            user = db.session.query(User).filter_by(id=self.user_id).first()
            user.isBlocked = False
            db.session.commit()

    def test_update_vault_keeps_current_session_and_tokens_active(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                json=self.payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(response.status_code, 201)

            current_st = SessionTokenRepo().get_session_token(self.session_token)
            current_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(self.refresh_token.encode()).hexdigest()
            ).one()

            self.assertIsNone(current_st.session.revoke_timestamp)
            self.assertIsNone(current_st.revoke_timestamp)
            self.assertIsNone(current_rt.revoke_timestamp)

            whoami_resp = self.client.get(
                "/api/v1/whoami",
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(whoami_resp.status_code, 200)

            refresh_resp = self.client.put(
                "/api/v1/auth/refresh",
                cookies={
                    "session-token": self.session_token,
                    "refresh-token": self.refresh_token,
                },
            )
            self.assertEqual(refresh_resp.status_code, 200)

    def test_update_vault_revokes_all_other_sessions_and_tokens(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).one()
            other_st_1, other_rt_1 = utils.generate_new_session(user=user, ip_address="1.1.1.1")
            other_st_2, other_rt_2 = utils.generate_new_session(user=user, ip_address="8.8.8.8")

            before_ts = dt.datetime.now(dt.UTC).timestamp()
            response = self.client.put(
                self.endpoint,
                json=self.payload,
                cookies={"session-token": self.session_token},
            )
            after_ts = dt.datetime.now(dt.UTC).timestamp()
            self.assertEqual(response.status_code, 201)

            current_st = SessionTokenRepo().get_session_token(self.session_token)
            self.assertIsNone(current_st.session.revoke_timestamp)
            self.assertIsNone(current_st.revoke_timestamp)

            for st_raw, rt_raw in ((other_st_1, other_rt_1), (other_st_2, other_rt_2)):
                st = SessionTokenRepo().get_session_token(st_raw)
                rt = db.session.query(RefreshTokenModel).filter_by(
                    hashed_token=sha256(rt_raw.encode()).hexdigest()
                ).one()

                self.assertIsNotNone(st.session.revoke_timestamp)
                self.assertGreaterEqual(float(st.session.revoke_timestamp), before_ts)
                self.assertLessEqual(float(st.session.revoke_timestamp), after_ts)
                self.assertIsNotNone(st.revoke_timestamp)
                self.assertIsNotNone(rt.revoke_timestamp)

                self.client.cookies.clear()
                whoami_resp = self.client.get(
                    "/api/v1/whoami",
                    cookies={"session-token": st_raw},
                )
                self.assertEqual(whoami_resp.status_code, 403)

                refresh_resp = self.client.put(
                    "/api/v1/auth/refresh",
                    cookies={"session-token": st_raw, "refresh-token": rt_raw},
                )
                self.assertIn(refresh_resp.status_code, (401, 403))

    def test_update_vault_with_bearer_token_revokes_other_sessions_and_keeps_current(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).one()
            other_token, _ = utils.generate_new_session(user=user, ip_address=None)

            response = self.client.put(
                self.endpoint,
                json=self.payload,
                headers={"Authorization": f"Bearer {self.session_token}"},
            )
            self.assertEqual(response.status_code, 201)

            current_resp = self.client.get(
                "/api/v1/whoami",
                headers={"Authorization": f"Bearer {self.session_token}"},
            )
            self.assertEqual(current_resp.status_code, 200)

            other_resp = self.client.get(
                "/api/v1/whoami",
                headers={"Authorization": f"Bearer {other_token}"},
            )
            self.assertEqual(other_resp.status_code, 403)

    def test_update_vault_revokes_sibling_tokens_in_current_session(self):
        with self.flask_application.app.app_context():
            st_repo = SessionTokenRepo()
            current_st = st_repo.get_session_token(self.session_token)
            sibling_st_id, sibling_st_raw = st_repo.generate_session_token(
                self.user_id, session=current_st.session
            )
            sibling_rt_raw = refresh_token_helper.generate_refresh_token(
                self.user_id, sibling_st_id, session=current_st.session
            )

            response = self.client.put(
                self.endpoint,
                json=self.payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(response.status_code, 201)

            db.session.expire_all()
            current_st = st_repo.get_session_token(self.session_token)
            sibling_st = st_repo.get_session_token(sibling_st_raw)
            current_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(self.refresh_token.encode()).hexdigest()
            ).one()
            sibling_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(sibling_rt_raw.encode()).hexdigest()
            ).one()

            self.assertIsNone(current_st.session.revoke_timestamp)
            self.assertIsNone(current_st.revoke_timestamp)
            self.assertIsNone(current_rt.revoke_timestamp)
            self.assertIsNotNone(sibling_st.revoke_timestamp)
            self.assertIsNotNone(sibling_rt.revoke_timestamp)

            self.client.cookies.clear()
            sibling_whoami = self.client.get(
                "/api/v1/whoami",
                cookies={"session-token": sibling_st_raw},
            )
            self.assertEqual(sibling_whoami.status_code, 403)

    def test_update_vault_preserves_existing_revoke_timestamps(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).one()
            old_st_raw, old_rt_raw = utils.generate_new_session(user=user, ip_address=None)

            original_ts = "1700000000.0"
            old_st = SessionTokenRepo().get_session_token(old_st_raw)
            old_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(old_rt_raw.encode()).hexdigest()
            ).one()
            old_st.session.revoke_timestamp = original_ts
            old_st.revoke_timestamp = original_ts
            old_rt.revoke_timestamp = original_ts
            db.session.commit()

            response = self.client.put(
                self.endpoint,
                json=self.payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(response.status_code, 201)

            db.session.expire_all()
            old_st = SessionTokenRepo().get_session_token(old_st_raw)
            old_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(old_rt_raw.encode()).hexdigest()
            ).one()
            self.assertEqual(str(old_st.session.revoke_timestamp), original_ts)
            self.assertEqual(str(old_st.revoke_timestamp), original_ts)
            self.assertEqual(str(old_rt.revoke_timestamp), original_ts)

    def test_update_vault_does_not_revoke_other_users_sessions(self):
        with self.flask_application.app.app_context():
            other_user = db.session.query(User).filter_by(id=self.other_user_id).one()
            other_user_st_raw, other_user_rt_raw = utils.generate_new_session(
                user=other_user, ip_address="9.9.9.9"
            )

            response = self.client.put(
                self.endpoint,
                json=self.payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(response.status_code, 201)

            other_user_st = SessionTokenRepo().get_session_token(other_user_st_raw)
            other_user_rt = db.session.query(RefreshTokenModel).filter_by(
                hashed_token=sha256(other_user_rt_raw.encode()).hexdigest()
            ).one()
            self.assertIsNone(other_user_st.session.revoke_timestamp)
            self.assertIsNone(other_user_st.revoke_timestamp)
            self.assertIsNone(other_user_rt.revoke_timestamp)

            self.client.cookies.clear()
            whoami_resp = self.client.get(
                "/api/v1/whoami",
                cookies={"session-token": other_user_st_raw},
            )
            self.assertEqual(whoami_resp.status_code, 200)

    def test_update_vault_failure_does_not_revoke_any_sessions(self):
        with self.flask_application.app.app_context():
            user = db.session.query(User).filter_by(id=self.user_id).one()
            second_st_raw, second_rt_raw = utils.generate_new_session(user=user, ip_address=None)

            bad_passphrase_payload = {**self.payload, "old_passphrase": "wrong"}
            resp_403 = self.client.put(
                self.endpoint,
                json=bad_passphrase_payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(resp_403.status_code, 403)

            missing_field_payload = {**self.payload, "new_passphrase": ""}
            resp_400 = self.client.put(
                self.endpoint,
                json=missing_field_payload,
                cookies={"session-token": self.session_token},
            )
            self.assertEqual(resp_400.status_code, 400)

            for st_raw, rt_raw in (
                (self.session_token, self.refresh_token),
                (second_st_raw, second_rt_raw),
            ):
                st = SessionTokenRepo().get_session_token(st_raw)
                rt = db.session.query(RefreshTokenModel).filter_by(
                    hashed_token=sha256(rt_raw.encode()).hexdigest()
                ).one()
                self.assertIsNone(st.session.revoke_timestamp)
                self.assertIsNone(st.revoke_timestamp)
                self.assertIsNone(rt.revoke_timestamp)
    
