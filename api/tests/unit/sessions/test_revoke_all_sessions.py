import datetime as dt
import unittest
from unittest.mock import patch
from uuid import uuid4

from Utils import utils
from app import app
from database.db import db
from database.session_repo import SessionRepo
from database.session_token_repo import SessionTokenRepo
from database.user_repo import User as UserRepo
from environment import conf
from freezegun import freeze_time
from zero_totp_db_model.model import (
    Session as SessionModel,
    SessionToken as SessionTokenModel,
    User as UserModel,
)


class TestRevokeAllSessions(unittest.TestCase):

    def setUp(self):
        if conf.database.database_uri != "sqlite:///:memory:":
            raise RuntimeError("Test must be run with in memory database")
        self.flask_application = app
        self.client = self.flask_application.test_client()
        self.endpoint = "/api/v1/user/sessions/invalidate-all"
        self.whoami_endpoint = "/api/v1/whoami"
        self.refresh_endpoint = "/api/v1/auth/refresh"

        assert conf.features.emails is not None
        self.original_require_email_validation = conf.features.emails.require_email_validation
        conf.features.emails.require_email_validation = True

        self.user_repo = UserRepo()
        self.session_repo = SessionRepo()
        self.session_token_repo = SessionTokenRepo()

        with self.flask_application.app.app_context():
            db.create_all()

            user1 = self.user_repo.create(
                username="user1",
                email="user1@zero-totp.com",
                password="password1",
                randomSalt="salt1",
                passphraseSalt="psalt1",
                today="01/01/2001",
                isVerified=True,
                isBlocked=False,
            )
            self.user1_id = user1.id

            user2 = self.user_repo.create(
                username="user2",
                email="user2@zero-totp.com",
                password="password2",
                randomSalt="salt2",
                passphraseSalt="psalt2",
                today="01/01/2001",
                isVerified=True,
                isBlocked=False,
            )
            self.user2_id = user2.id

            blocked_user = self.user_repo.create(
                username="blocked_user",
                email="blocked@zero-totp.com",
                password="password3",
                randomSalt="salt3",
                passphraseSalt="psalt3",
                today="01/01/2001",
                isVerified=True,
                isBlocked=True,
            )
            self.blocked_user_id = blocked_user.id

            unverified_user = self.user_repo.create(
                username="unverified_user",
                email="unverified@zero-totp.com",
                password="password4",
                randomSalt="salt4",
                passphraseSalt="psalt4",
                today="01/01/2001",
                isVerified=False,
                isBlocked=False,
            )
            self.unverified_user_id = unverified_user.id



            db.session.commit()

            self.user1_session_token, self.user1_refresh_token = utils.generate_new_session(
                user=user1, ip_address="1.1.1.1"
            )
            self.user2_session_token, self.user2_refresh_token = utils.generate_new_session(
                user=user2, ip_address="8.8.8.8"
            )
            self.blocked_user_session_token, _ = utils.generate_new_session(
                user=blocked_user, ip_address=None
            )
            self.unverified_user_session_token, _ = utils.generate_new_session(
                user=unverified_user, ip_address=None
            )

    def tearDown(self):
        if conf.features.emails is not None:
            conf.features.emails.require_email_validation = self.original_require_email_validation
        self.client.cookies.clear()
        with self.flask_application.app.app_context():
            db.session.remove()
            db.drop_all()
            patch.stopall()

    ############################################
    ## Nominal / Happy-path invalidation flow ##
    ############################################

    def test_invalidate_all_sessions_single_session(self):
        with self.flask_application.app.app_context():
            before_ts = dt.datetime.now(dt.UTC).timestamp()
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            after_ts = dt.datetime.now(dt.UTC).timestamp()

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})
            self.assertIsInstance(response.json()["success"], bool)

            sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            self.assertEqual(len(sessions), 1)
            self.assertIsNotNone(sessions[0].revoke_timestamp)
            self.assertGreaterEqual(float(sessions[0].revoke_timestamp), before_ts)
            self.assertLessEqual(float(sessions[0].revoke_timestamp), after_ts)

    def test_invalidate_all_sessions_multiple_sessions(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            extra_tokens = [
                utils.generate_new_session(user=user1, ip_address=ip)[0]
                for ip in [None, "1.0.0.1", "2001:4860:4860::8888", "9.9.9.9"]
            ]

            all_sessions_before = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            self.assertEqual(len(all_sessions_before), 5)
            for s in all_sessions_before:
                self.assertIsNone(s.revoke_timestamp)

            before_ts = dt.datetime.now(dt.UTC).timestamp()
            # Trigger invalidation from one of the newly created sessions
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": extra_tokens[2]},
            )
            after_ts = dt.datetime.now(dt.UTC).timestamp()

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})

            all_sessions_after = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            self.assertEqual(len(all_sessions_after), 5)
            for s in all_sessions_after:
                self.assertIsNotNone(s.revoke_timestamp)
                self.assertGreaterEqual(float(s.revoke_timestamp), before_ts)
                self.assertLessEqual(float(s.revoke_timestamp), after_ts)

    def test_invalidate_all_sessions_with_bearer_token(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            second_session_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            response = self.client.put(
                self.endpoint,
                headers={"Authorization": f"Bearer {self.user1_session_token}"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})

            sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            self.assertEqual(len(sessions), 2)
            for s in sessions:
                self.assertIsNotNone(s.revoke_timestamp)

            # Both Bearer tokens must now be rejected
            for token in (self.user1_session_token, second_session_token):
                followup = self.client.get(
                    self.whoami_endpoint,
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(followup.status_code, 403)


    def test_invalidate_all_sessions_with_mixed_session_states(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            already_revoked_token, _ = utils.generate_new_session(user=user1, ip_address=None)
            expired_session_token, _ = utils.generate_new_session(user=user1, ip_address=None)
            active_session_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            already_revoked_session = self.session_token_repo.get_session_token(already_revoked_token).session
            self.session_repo.revoke(already_revoked_session.id)

            expired_session = self.session_token_repo.get_session_token(expired_session_token).session
            expired_session.expiration_timestamp = (dt.datetime.now(dt.UTC) - dt.timedelta(days=1)).timestamp()
            db.session.commit()

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": active_session_token},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})

            all_sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            self.assertEqual(len(all_sessions), 4)
            for s in all_sessions:
                self.assertIsNotNone(s.revoke_timestamp)

    #################################################
    ## Post-invalidation effects & token lifecycle ##
    #################################################

    def test_invalidated_sessions_cannot_access_protected_endpoints_afterwards(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            second_token, _ = utils.generate_new_session(user=user1, ip_address=None)
            third_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 200)

            for token in (self.user1_session_token, second_token, third_token):
                self.client.cookies.clear()
                whoami_resp = self.client.get(
                    self.whoami_endpoint,
                    cookies={"session-token": token},
                )
                self.assertEqual(whoami_resp.status_code, 403)
                self.assertEqual(whoami_resp.json()["detail"], "Session expired")

                repeat_invalidate_resp = self.client.put(
                    self.endpoint,
                    cookies={"session-token": token},
                )
                self.assertEqual(repeat_invalidate_resp.status_code, 403)
                self.assertEqual(repeat_invalidate_resp.json()["detail"], "Session expired")

    def test_invalidated_sessions_rejected_immediately_at_same_frozen_timestamp(self):
        frozen_dt = dt.datetime.now(dt.UTC)
        with self.flask_application.app.app_context(), freeze_time(frozen_dt):
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 200)

            followup = self.client.get(
                self.whoami_endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(followup.status_code, 403)

    def test_invalidated_sessions_cannot_refresh_tokens_web_or_mobile(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            mobile_session_token, mobile_refresh_token = utils.generate_new_session(
                user=user1, ip_address=None
            )

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 200)

            # Cookie-based web refresh flow must fail with 403
            self.client.cookies.clear()
            web_refresh_resp = self.client.put(
                self.refresh_endpoint,
                cookies={
                    "session-token": self.user1_session_token,
                    "refresh-token": self.user1_refresh_token,
                },
            )
            self.assertEqual(web_refresh_resp.status_code, 403)

            # Body-based mobile refresh flow must also fail with 403
            self.client.cookies.clear()
            mobile_refresh_resp = self.client.put(
                self.refresh_endpoint,
                headers={"Origin": "capacitor://localhost"},
                json={
                    "session-token": mobile_session_token,
                    "refresh-token": mobile_refresh_token,
                },
            )
            self.assertEqual(mobile_refresh_resp.status_code, 403)

    def test_invalidate_all_sessions_after_token_refresh_revokes_rotated_session(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            other_session_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            refresh_resp = self.client.put(
                self.refresh_endpoint,
                headers={"Origin": "capacitor://localhost"},
                json={
                    "session-token": self.user1_session_token,
                    "refresh-token": self.user1_refresh_token,
                },
            )
            self.assertEqual(refresh_resp.status_code, 200)
            rotated_session_token = refresh_resp.json()["session_token"]
            rotated_refresh_token = refresh_resp.json()["refresh_token"]

            self.client.cookies.clear()
            invalidate_resp = self.client.put(
                self.endpoint,
                cookies={"session-token": rotated_session_token},
            )
            self.assertEqual(invalidate_resp.status_code, 200)
            self.assertEqual(invalidate_resp.json(), {"success": True})

            for token in (rotated_session_token, other_session_token):
                self.client.cookies.clear()
                check_resp = self.client.get(
                    self.whoami_endpoint,
                    cookies={"session-token": token},
                )
                self.assertEqual(check_resp.status_code, 403)

            self.client.cookies.clear()
            refresh_again_resp = self.client.put(
                self.refresh_endpoint,
                headers={"Origin": "capacitor://localhost"},
                json={
                    "session-token": rotated_session_token,
                    "refresh-token": rotated_refresh_token,
                },
            )
            self.assertEqual(refresh_again_resp.status_code, 403)

    def test_new_session_created_after_invalidate_all_works_normally(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 200)

            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            new_session_token, _ = utils.generate_new_session(user=user1, ip_address="1.1.1.1")

            new_session_entry = self.session_token_repo.get_session_token(new_session_token).session
            self.assertIsNone(new_session_entry.revoke_timestamp)

            # Old session token remains unusable
            self.client.cookies.clear()
            old_resp = self.client.get(
                self.whoami_endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(old_resp.status_code, 403)

            # New session token works on protected endpoints and can invalidate again
            self.client.cookies.clear()
            new_whoami_resp = self.client.get(
                self.whoami_endpoint,
                cookies={"session-token": new_session_token},
            )
            self.assertEqual(new_whoami_resp.status_code, 200)

            new_invalidate_resp = self.client.put(
                self.endpoint,
                cookies={"session-token": new_session_token},
            )
            self.assertEqual(new_invalidate_resp.status_code, 200)
            self.assertEqual(new_invalidate_resp.json(), {"success": True})

    ############################
    ## Multi-user isolation   ##
    ############################

    def test_invalidate_all_sessions_does_not_affect_other_users(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            user2 = db.session.query(UserModel).filter_by(id=self.user2_id).one()

            utils.generate_new_session(user=user1, ip_address=None)
            utils.generate_new_session(user=user1, ip_address=None)
            user2_extra_token, _ = utils.generate_new_session(user=user2, ip_address=None)

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})

            user1_sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            user2_sessions = db.session.query(SessionModel).filter_by(user_id=self.user2_id).all()
            self.assertEqual(len(user1_sessions), 3)
            self.assertEqual(len(user2_sessions), 2)

            for s in user1_sessions:
                self.assertIsNotNone(s.revoke_timestamp)
            for s in user2_sessions:
                self.assertIsNone(s.revoke_timestamp)

            # User 2's sessions and refresh flow remain completely functional
            for token in (self.user2_session_token, user2_extra_token):
                self.client.cookies.clear()
                user2_whoami = self.client.get(
                    self.whoami_endpoint,
                    cookies={"session-token": token},
                )
                self.assertEqual(user2_whoami.status_code, 200)
                self.assertEqual(user2_whoami.json()["id"], self.user2_id)

            self.client.cookies.clear()
            user2_refresh = self.client.put(
                self.refresh_endpoint,
                cookies={
                    "session-token": self.user2_session_token,
                    "refresh-token": self.user2_refresh_token,
                },
            )
            self.assertEqual(user2_refresh.status_code, 200)

    ########################################################
    ## Authentication & session/token validation (401/403) ##
    ########################################################

    def test_invalidate_all_sessions_no_authentication(self):
        with self.flask_application.app.app_context():
            response = self.client.put(self.endpoint)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["detail"], "No authorization token provided")

            user1_session = db.session.query(SessionModel).filter_by(user_id=self.user1_id).one()
            self.assertIsNone(user1_session.revoke_timestamp)

    def test_invalidate_all_sessions_unknown_session_cookie(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": str(uuid4())},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Invalid session token")

            user1_session = db.session.query(SessionModel).filter_by(user_id=self.user1_id).one()
            self.assertIsNone(user1_session.revoke_timestamp)

    def test_invalidate_all_sessions_unknown_bearer_token(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                headers={"Authorization": f"Bearer {uuid4()}"},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Invalid session token")

            user1_session = db.session.query(SessionModel).filter_by(user_id=self.user1_id).one()
            self.assertIsNone(user1_session.revoke_timestamp)

    def test_invalidate_all_sessions_malformed_authorization_header(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                headers={"Authorization": f"Basic {self.user1_session_token}"},
            )
            self.assertEqual(response.status_code, 401)

            user1_session = db.session.query(SessionModel).filter_by(user_id=self.user1_id).one()
            self.assertIsNone(user1_session.revoke_timestamp)

    def test_invalidate_all_sessions_with_revoked_session_token(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            other_active_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            session_token_entry = self.session_token_repo.get_session_token(self.user1_session_token)
            self.session_token_repo.revoke(session_token_entry.id)

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Invalid session token")

            # Active parent sessions must NOT have been revoked
            other_session = self.session_token_repo.get_session_token(other_active_token).session
            self.assertIsNone(other_session.revoke_timestamp)

    def test_invalidate_all_sessions_with_expired_session_token(self):
        with self.flask_application.app.app_context():
            session_token_entry = self.session_token_repo.get_session_token(self.user1_session_token)
            db.session.query(SessionTokenModel).filter(
                SessionTokenModel.id == session_token_entry.id
            ).update({"expiration": (dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5)).timestamp()})
            db.session.commit()

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Session expired")

            user1_session = db.session.query(SessionModel).filter_by(user_id=self.user1_id).one()
            self.assertIsNone(user1_session.revoke_timestamp)

    def test_invalidate_all_sessions_with_expired_parent_session(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            second_active_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            first_session = self.session_token_repo.get_session_token(self.user1_session_token).session
            first_session.expiration_timestamp = (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=10)).timestamp()
            db.session.commit()

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Session expired")

            second_session = self.session_token_repo.get_session_token(second_active_token).session
            self.assertIsNone(second_session.revoke_timestamp)

    def test_invalidate_all_sessions_with_revoked_parent_session(self):
        with self.flask_application.app.app_context():
            user1 = db.session.query(UserModel).filter_by(id=self.user1_id).one()
            second_active_token, _ = utils.generate_new_session(user=user1, ip_address=None)

            first_session = self.session_token_repo.get_session_token(self.user1_session_token).session
            self.session_repo.revoke(first_session.id)

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Session expired")

            second_session = self.session_token_repo.get_session_token(second_active_token).session
            self.assertIsNone(second_session.revoke_timestamp)

    ###################################################
    ## User status / @require_active_user protection ##
    ###################################################

    def test_invalidate_all_sessions_blocked_user(self):
        with self.flask_application.app.app_context():
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.blocked_user_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json(), {"error": "User is blocked"})

            blocked_sessions = db.session.query(SessionModel).filter_by(
                user_id=self.blocked_user_id
            ).all()
            self.assertEqual(len(blocked_sessions), 1)
            self.assertIsNone(blocked_sessions[0].revoke_timestamp)

    def test_invalidate_all_sessions_unverified_user_when_verification_required(self):
        with self.flask_application.app.app_context():
            assert conf.features.emails is not None
            conf.features.emails.require_email_validation = True
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.unverified_user_session_token},
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json(), {"error": "Not verified"})

            unverified_sessions = db.session.query(SessionModel).filter_by(
                user_id=self.unverified_user_id
            ).all()
            self.assertEqual(len(unverified_sessions), 1)
            self.assertIsNone(unverified_sessions[0].revoke_timestamp)

    def test_invalidate_all_sessions_unverified_user_when_verification_not_required(self):
        with self.flask_application.app.app_context():
            assert conf.features.emails is not None
            conf.features.emails.require_email_validation = False
            unverified_user = db.session.query(UserModel).filter_by(
                id=self.unverified_user_id
            ).one()
            utils.generate_new_session(user=unverified_user, ip_address=None)

            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.unverified_user_session_token},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"success": True})

            unverified_sessions = db.session.query(SessionModel).filter_by(
                user_id=self.unverified_user_id
            ).all()
            self.assertEqual(len(unverified_sessions), 2)
            for s in unverified_sessions:
                self.assertIsNotNone(s.revoke_timestamp)

    def test_invalidate_all_sessions_when_user_not_found_returns_401(self):
        with (
            self.flask_application.app.app_context(),
            patch("database.user_repo.User.getById", return_value=None),
        ):
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json(), {"error": "Unauthorized"})

    ##########################################
    ## Error handling & HTTP method checks  ##
    ##########################################

    def test_invalidate_all_sessions_repo_failure_returns_500(self):
        with (
            self.flask_application.app.app_context(),
            patch.object(
                SessionRepo,
                "revoke_all_session_by_userid",
                return_value=False,
            ) as mock_revoke_all,
        ):
            response = self.client.put(
                self.endpoint,
                cookies={"session-token": self.user1_session_token},
            )
            self.assertEqual(response.status_code, 500)
            self.assertEqual(response.json(), {"success": False})
            self.assertIsInstance(response.json()["success"], bool)
            mock_revoke_all.assert_called_once_with(self.user1_id)

    def test_invalidate_all_sessions_unsupported_http_methods(self):
        with self.flask_application.app.app_context():
            cookies = {"session-token": self.user1_session_token}
            self.assertEqual(self.client.get(self.endpoint, cookies=cookies).status_code, 405)
            self.assertEqual(self.client.post(self.endpoint, cookies=cookies).status_code, 405)
            self.assertEqual(self.client.delete(self.endpoint, cookies=cookies).status_code, 405)


class TestSessionRepoRevokeAll(unittest.TestCase):

    def setUp(self):
        if conf.database.database_uri != "sqlite:///:memory:":
            raise RuntimeError("Test must be run with in memory database")
        self.flask_application = app
        self.user_repo = UserRepo()
        self.session_repo = SessionRepo()

        with self.flask_application.app.app_context():
            db.create_all()
            user1 = self.user_repo.create(
                username="repo_user1",
                email="repo_user1@zero-totp.com",
                password="password",
                randomSalt="salt",
                passphraseSalt="psalt",
                today="01/01/2001",
                isVerified=True,
            )
            self.user1_id = user1.id

            user2 = self.user_repo.create(
                username="repo_user2",
                email="repo_user2@zero-totp.com",
                password="password",
                randomSalt="salt",
                passphraseSalt="psalt",
                today="01/01/2001",
                isVerified=True,
            )
            self.user2_id = user2.id

            user_no_sessions = self.user_repo.create(
                username="repo_user_empty",
                email="repo_empty@zero-totp.com",
                password="password",
                randomSalt="salt",
                passphraseSalt="psalt",
                today="01/01/2001",
                isVerified=True,
            )
            self.user_no_sessions_id = user_no_sessions.id
            db.session.commit()

            for _ in range(3):
                utils.generate_new_session(user=user1, ip_address=None)
            utils.generate_new_session(user=user2, ip_address=None)

    def tearDown(self):
        with self.flask_application.app.app_context():
            db.session.remove()
            db.drop_all()
            patch.stopall()

    def test_repo_revoke_all_session_by_userid_revokes_only_target_user(self):
        with self.flask_application.app.app_context():
            result = self.session_repo.revoke_all_session_by_userid(self.user1_id)
            self.assertTrue(result)

            user1_sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            user2_sessions = db.session.query(SessionModel).filter_by(user_id=self.user2_id).all()
            self.assertEqual(len(user1_sessions), 3)
            self.assertEqual(len(user2_sessions), 1)
            for s in user1_sessions:
                self.assertIsNotNone(s.revoke_timestamp)
            self.assertIsNone(user2_sessions[0].revoke_timestamp)

    def test_repo_revoke_all_session_by_userid_when_user_has_no_sessions(self):
        with self.flask_application.app.app_context():
            result = self.session_repo.revoke_all_session_by_userid(self.user_no_sessions_id)
            self.assertTrue(result)

            user1_sessions = db.session.query(SessionModel).filter_by(user_id=self.user1_id).all()
            for s in user1_sessions:
                self.assertIsNone(s.revoke_timestamp)
