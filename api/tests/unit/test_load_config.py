import io
import os
import sys
import unittest
from unittest.mock import patch

import yaml

CONFIG_PATH = "./config/config.yml"
GEOIP_DB_PATH = "./geoip/GeoLite2-City.mmdb"

RESSOURCES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ressources")


def read_config_file(name):
    """Read one of the YAML config files from tests/ressources."""
    with open(os.path.join(RESSOURCES_DIR, name), "r") as f:
        return f.read()


def reload_environment_with_config(config_text, env_vars=None):
    real_open = open

    def fake_open(path, mode="r", *args, **kwargs):
        path = str(path)
        if path == CONFIG_PATH:
            return io.StringIO(config_text)
        if path == GEOIP_DB_PATH:
            return io.StringIO("")
        return real_open(path, mode, *args, **kwargs)

    sys.modules.pop("environment", None)
    with patch("builtins.open", new=fake_open), \
            patch("logging.basicConfig"), \
            patch.dict(os.environ, env_vars or {}):
        import environment
    return environment


class TestLoadConfig(unittest.TestCase):


    def setUp(self):
        # Keep a reference to the module instance used by the rest of the
        # test suite so it can be restored after each test.
        self._original_environment = sys.modules.get("environment")

    def tearDown(self):
        sys.modules.pop("environment", None)
        if self._original_environment is not None:
            sys.modules["environment"] = self._original_environment

    def test_loading_test_config(self):
        env = reload_environment_with_config(read_config_file("test-config.yml"))
        conf = env.conf

        # environment
        self.assertEqual(conf.environment.type, "development")
        self.assertEqual(conf.environment.domain, "test.zero-totp.com")
        self.assertEqual(conf.environment.frontend_URI, "https://test.zero-totp.com")
        self.assertEqual(
            conf.environment.callback_URI,
            "https://test.zero-totp.com/api/v1/google-drive/oauth/callback",
        )

        # api
        self.assertEqual(conf.api.port, 8080)  # default
        self.assertEqual(conf.api.version, "0.0.0")  # read from the real VERSION file
        self.assertEqual(conf.api.build, "0000000")
        self.assertEqual(conf.api.private_key_path, "./tests/ressources/test_private.pem")
        self.assertEqual(conf.api.public_key_path, "./tests/ressources/test_public.pem")
        self.assertIsInstance(conf.api.server_side_encryption_key, bytes)
        self.assertEqual(len(conf.api.server_side_encryption_key), 32)  # PBKDF2 dkLen
        self.assertIsNone(conf.api.trusted_proxy)
        self.assertEqual(conf.api.session_token_validity, 600)  # default
        self.assertEqual(conf.api.refresh_token_validity, 86400)  # default
        self.assertEqual(conf.api.session_validity, 604800)  # default

        # database
        self.assertEqual(conf.database.database_uri, "sqlite:///:memory:")

        # features
        self.assertTrue(conf.features.emails.require_email_validation)
        self.assertEqual(conf.features.emails.sender_address, "Zero-TOTP <zero-totp@example.com>")
        self.assertEqual(conf.features.emails.smtp_server, "smtp.example.com")
        self.assertEqual(conf.features.emails.smtp_port, 587)
        self.assertEqual(conf.features.emails.smtp_username, "username")
        # EmailsConfig stores email_smtp_password as sender_password
        self.assertEqual(conf.features.emails.sender_password, "password")

        self.assertEqual(conf.features.rate_limiting.login_attempts_limit_per_ip, 10)
        self.assertEqual(conf.features.rate_limiting.login_ban_time, 15)
        self.assertEqual(conf.features.rate_limiting.send_email_attempts_limit_per_user, 5)
        self.assertEqual(conf.features.rate_limiting.email_ban_time, 60)

        self.assertIsNone(conf.features.sentry)  # commented out in the yaml
        self.assertEqual(conf.features.backup_config.backup_minimum_count, 20)  # default
        self.assertEqual(conf.features.backup_config.max_age_in_days, 30)  # default
        self.assertTrue(conf.features.signup_enabled)  # default

        self.assertTrue(conf.features.google_drive.enabled)
        self.assertEqual(
            conf.features.google_drive.client_secret_file_path,
            "./tests/ressources/fake_client_secret.json",
        )

        self.assertTrue(conf.features.ip_geolocation.enabled)
        self.assertEqual(conf.features.ip_geolocation.geoip_database_path, GEOIP_DB_PATH)

    def test_missing_required_section_exits(self):
        # Remove the whole "database" section from test-config.yml:
        # Config.__init__ must log the error and exit(1).
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        del raw["database"]
        with self.assertRaises(SystemExit):
            reload_environment_with_config(yaml.safe_dump(raw))

    def test_invalid_yaml_exits(self):
        with self.assertRaises(SystemExit):
            reload_environment_with_config("api: [unclosed")

    def test_superseed_config_without_env_vars_exits(self):
        # The ${VAR} placeholders must be resolved from the environment;
        # when a used one is missing, reading the value raises KeyError and
        # the API exits.
        with patch.dict(os.environ):  # copy, so we can safely remove vars
            for var in ("FLASK_SECRET_KEY", "SSE_KEY", "SQL_PASSORD", "SMTP_PASS"):
                os.environ.pop(var, None)
            with self.assertRaises(SystemExit):
                reload_environment_with_config(read_config_file("test-config-superseed.yml"))

    def test_superseed_config_env_vars_are_substituted(self):
        env_vars = {
            "FLASK_SECRET_KEY": "s" * 64,  # test_conf requires >= 64 chars
            "SSE_KEY": "test_sse_key",
            "SQL_PASSORD": "test_sql_password",
            "SMTP_PASS": "test_smtp_password",
        }
        raw_conf = yaml.safe_load(read_config_file("test-config-superseed.yml"))
        with patch.dict(os.environ, env_vars), patch("logging.basicConfig"):
            from environment import Config
            conf = Config(raw_conf)

        self.assertEqual(conf.api.flask_secret_key, env_vars["FLASK_SECRET_KEY"])
        self.assertIsInstance(conf.api.server_side_encryption_key, bytes)
        self.assertEqual(
            conf.database.database_uri,
            "mysql://user:test_sql_password@host:port/db_name",
        )
        self.assertEqual(conf.features.emails.sender_password, env_vars["SMTP_PASS"])
        self.assertTrue(conf.features.emails.require_email_validation)

    def test_missing_env_var_of_enabled_feature_exits(self):
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        raw["features"]["emails"]["email_smtp_password"] = "${SMTP_PASS}"
        with patch.dict(os.environ):
            os.environ.pop("SMTP_PASS", None)
            with self.assertLogs(level="ERROR") as logs, self.assertRaises(SystemExit):
                reload_environment_with_config(yaml.safe_dump(raw))
        self.assertTrue(any("SMTP_PASS is not set" in line for line in logs.output))

    def test_missing_env_var_of_disabled_feature_is_ignored(self):
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        raw["features"]["emails"]["require_email_validation"] = False
        raw["features"]["emails"]["email_smtp_password"] = "${SMTP_PASS}"
        raw["features"]["google_drive_backup"] = {"enabled": False, "client_secret_file_path": "${DRIVE_PATH}"}
        raw["features"]["ip_geolocation"] = {"enabled": False, "geoip_database_path": "${GEOIP_PATH}"}
        raw["api"]["health_check"] = {"node_check_enabled": False, "node_name_hmac_secret": "${NODE_SECRET}"}
        with patch.dict(os.environ):
            for var in ("SMTP_PASS", "DRIVE_PATH", "GEOIP_PATH", "NODE_SECRET"):
                os.environ.pop(var, None)
            conf = reload_environment_with_config(yaml.safe_dump(raw)).conf
        self.assertFalse(conf.features.emails.require_email_validation)
        self.assertFalse(conf.features.google_drive.enabled)
        self.assertFalse(conf.features.ip_geolocation.enabled)
        self.assertFalse(conf.api.node_check_enabled)

    def test_empty_server_side_encryption_key_exits(self):
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        raw["api"]["server_side_encryption_key"] = "${SSE_KEY}"
        with self.assertLogs(level="ERROR") as logs, self.assertRaises(SystemExit):
            reload_environment_with_config(yaml.safe_dump(raw), {"SSE_KEY": ""})
        self.assertTrue(any("server_side_encryption_key is empty" in line for line in logs.output))

    def test_boolean_values_from_env_vars(self):
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        raw["features"]["emails"]["require_email_validation"] = "${BOOL_VAR}"
        raw["api"]["health_check"] = {
            "node_check_enabled": "${BOOL_VAR}",
            "node_name": "node",
            "node_name_hmac_secret": "secret",
        }
        for value, expected in (("true", True), ("True", True), ("false", False), ("False", False)):
            with self.subTest(value=value):
                conf = reload_environment_with_config(yaml.safe_dump(raw), {"BOOL_VAR": value}).conf
                self.assertIs(conf.features.emails.require_email_validation, expected)
                self.assertIs(conf.api.node_check_enabled, expected)

    def test_invalid_boolean_values_exit(self):
        for section, key in (("emails", "require_email_validation"), ("health_check", "node_check_enabled")):
            for value in ("", "maybe", 1, None):
                with self.subTest(key=key, value=value):
                    raw = yaml.safe_load(read_config_file("test-config.yml"))
                    parent = raw["features"] if section == "emails" else raw["api"]
                    parent.setdefault(section, {})[key] = value
                    with self.assertLogs(level="ERROR") as logs, self.assertRaises(SystemExit):
                        reload_environment_with_config(yaml.safe_dump(raw))
                    self.assertTrue(any(f"{key} is not a boolean" in line for line in logs.output))

    def test_empty_node_health_check_values_are_rejected(self):
        for key in ("node_name", "node_name_hmac_secret"):
            with self.subTest(key=key):
                raw = yaml.safe_load(read_config_file("test-config.yml"))
                raw["api"]["health_check"] = {
                    "node_check_enabled": True,
                    "node_name": "node",
                    "node_name_hmac_secret": "secret",
                    key: "${NODE_VAR}",
                }
                with self.assertRaisesRegex(AssertionError, f"{key} is empty"):
                    reload_environment_with_config(yaml.safe_dump(raw), {"NODE_VAR": ""})

    def test_env_vars_are_substituted_in_lists(self):
        raw = yaml.safe_load(read_config_file("test-config.yml"))
        raw["api"]["trusted_proxy"] = ["${PROXY_IP}"]
        conf = reload_environment_with_config(yaml.safe_dump(raw), {"PROXY_IP": "10.0.0.0/8"}).conf
        self.assertEqual([str(ip) for ip in conf.api.trusted_proxy], ["10.0.0.0/8"])




if __name__ == "__main__":
    unittest.main()
