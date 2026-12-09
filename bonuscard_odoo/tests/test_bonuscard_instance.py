from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request

from odoo.addons.bonuscard_odoo.models.bonuscard_api_service import (
    _CONNECTION_TEST_PROBE_QUERY,
    BonuscardHttpError,
)
from odoo.addons.bonuscard_odoo.models.bonuscard_instance import (
    _CTX_SKIP_CURRENT_ENFORCEMENT,
)
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestBonuscardInstance(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.instance_model = cls.env["bonuscard.connector.instance"]

    def test_connector_access_by_group(self):
        operations = ("create", "read", "write", "unlink")
        for role, group, expected in (
            ("internal", "base.group_user", set()),
            (
                "user",
                "bonuscard_odoo.bonuscard_odoo_group_user",
                {"create", "read", "write"},
            ),
            ("manager", "bonuscard_odoo.bonuscard_odoo_group_manager", set(operations)),
        ):
            with self.subTest(role=role):
                user = new_test_user(self.env, login=f"connector-{role}", groups=group)
                connector = self.instance_model.with_user(user)
                self.assertEqual(
                    {op for op in operations if connector.has_access(op)}, expected
                )

    def test_create_connection(self):
        record = self.instance_model.create(
            {
                "name": "Test Bonuscard",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        self.assertEqual(record.connection_status, "unknown")
        self.assertEqual(record.api_culture, "en-GB")

    def test_build_basic_auth_header(self):
        record = self.instance_model.create(
            {
                "name": "Header Test",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
                "api_culture": "en-GB",
            }
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_instance.BonuscardConnectorInstance._resolve_bc_culture",
            return_value="en-GB",
        ):
            headers = record._build_headers()
        self.assertEqual(headers["Authorization"], "Basic ZGVtby11c2VyOmRlbW8tcGFzcw==")
        self.assertEqual(headers["BC-Culture"], "en-GB")

    def test_map_odoo_lang_to_bc_culture(self):
        map_lang = self.instance_model._map_odoo_lang_to_bc_culture
        self.assertEqual(map_lang("sv_SE"), "sv-SE")
        self.assertEqual(map_lang("sv-SE"), "sv-SE")
        self.assertEqual(map_lang("fi_FI"), "fi-FI")
        self.assertEqual(map_lang("nb_NO"), "nb-NO")
        self.assertEqual(map_lang("da_DK"), "da-DK")
        self.assertEqual(map_lang("en_US"), "en-GB")
        self.assertIsNone(map_lang("de_DE"))
        self.assertIsNone(map_lang(False))

    def test_resolve_bc_culture_prefers_supported_user_lang(self):
        record = self.instance_model.create(
            {
                "name": "Culture From Lang",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
                "api_culture": "en-GB",
            }
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_instance.BonuscardConnectorInstance._map_odoo_lang_to_bc_culture",
            return_value="sv-SE",
        ):
            self.assertEqual(record._resolve_bc_culture(), "sv-SE")

    def test_resolve_bc_culture_falls_back_to_api_culture(self):
        record = self.instance_model.create(
            {
                "name": "Culture Fallback",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
                "api_culture": "sv-SE",
            }
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_instance.BonuscardConnectorInstance._map_odoo_lang_to_bc_culture",
            return_value=None,
        ):
            self.assertEqual(record._resolve_bc_culture(), "sv-SE")

    def test_reject_invalid_base_url(self):
        with self.assertRaises(ValidationError):
            self.instance_model.create(
                {
                    "name": "Invalid URL",
                    "api_base_url": "web.bonuscard.com/api",
                    "api_username": "demo-user",
                    "api_password": "demo-pass",
                }
            )

    def test_action_test_connection_marks_status_ok(self):
        record = self.instance_model.create(
            {
                "name": "Connection OK",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.BonuscardApiService._test_connection",
            return_value={"ok": True},
        ):
            action = record.action_test_connection()

        self.assertEqual(record.connection_status, "ok")
        self.assertFalse(record.last_error)
        self.assertTrue(record.last_test_at)
        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "success")

    def test_action_test_connection_marks_status_error(self):
        record = self.instance_model.create(
            {
                "name": "Connection Error",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.BonuscardApiService._test_connection",
            side_effect=UserError("Auth failed"),
        ):
            action = record.action_test_connection()

        self.assertEqual(record.connection_status, "error")
        self.assertEqual(record.last_error, "Auth failed")
        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "danger")
        self.assertEqual(action["params"]["message"], "Auth failed")
        self.assertTrue(action["params"]["sticky"])

    # ------------------------------------------------------------------
    # BonuscardHttpError – custom exception carries the HTTP status code
    # ------------------------------------------------------------------

    def test_bonuscard_http_error_is_user_error(self):
        """BonuscardHttpError must be a subtype of UserError for backward compat."""
        err = BonuscardHttpError("Not Found", status_code=404)
        self.assertIsInstance(err, UserError)
        self.assertEqual(err.status_code, 404)

    def test_request_raises_bonuscard_http_error_on_http_failure(self):
        """request() wraps non-auth HTTPError in BonuscardHttpError with status code."""
        record = self.instance_model.create(
            {
                "name": "HTTP Error Test",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        http_err = HTTPError(
            url="https://web.bonuscard.com/api/",
            code=500,
            msg="Internal Server Error",
            hdrs={},
            fp=MagicMock(read=lambda: b"server error"),
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
            side_effect=http_err,
        ):
            with self.assertRaises(BonuscardHttpError) as ctx:
                service._request(record)

        self.assertEqual(ctx.exception.status_code, 500)

    def test_test_connection_succeeds_with_authenticated_search(self):
        """test_connection succeeds when SearchCustomers accepts the credentials."""
        record = self.instance_model.create(
            {
                "name": "Auth OK",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.BonuscardApiService._request",
            return_value={"customers": [], "error": False},
        ) as request_mock:
            result = service._test_connection(record)

        self.assertEqual(result, {"ok": True})
        request_mock.assert_called_once_with(
            record,
            endpoint="SearchCustomers",
            method="GET",
            params={"query": _CONNECTION_TEST_PROBE_QUERY},
        )

    def test_test_connection_raises_user_error_on_auth_failure(self):
        """test_connection fails when SearchCustomers rejects the credentials."""
        record = self.instance_model.create(
            {
                "name": "Auth Failed",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        http_err = HTTPError(
            url=f"https://web.bonuscard.com/api/SearchCustomers?query={_CONNECTION_TEST_PROBE_QUERY}",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=MagicMock(read=lambda: b""),
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
            side_effect=http_err,
        ):
            with self.assertRaises(UserError) as ctx:
                service._test_connection(record)

        self.assertIn("authentication failed", str(ctx.exception).lower())

    def test_action_test_connection_marks_error_on_bogus_credentials(self):
        """End-to-end: bogus credentials must not report connection_status=ok."""
        record = self.instance_model.create(
            {
                "name": "Bogus Credentials",
                "api_base_url": "https://test.bonuscard.com/api/",
                "api_username": "bogus-user",
                "api_password": "bogus-pass",
                "is_current": True,
            }
        )

        http_err = HTTPError(
            url=f"https://test.bonuscard.com/api/SearchCustomers?query={_CONNECTION_TEST_PROBE_QUERY}",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=MagicMock(read=lambda: b""),
        )

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
            side_effect=http_err,
        ):
            action = record.action_test_connection()

        self.assertEqual(record.connection_status, "error")
        self.assertIn("authentication failed", (record.last_error or "").lower())
        self.assertEqual(action["params"]["type"], "danger")
        self.assertIn("authentication failed", action["params"]["message"].lower())

    def test_search_customers_uses_query_params(self):
        record = self.instance_model.create(
            {
                "name": "Search Customers",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        with patch(
            "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.BonuscardApiService._request",
            return_value={"customers": [{"id": 1, "recruitmentCode": "WLKT6"}]},
        ) as request_mock:
            customers = service._search_customers(record, "0707654321")

        self.assertEqual(customers, [{"id": 1, "recruitmentCode": "WLKT6"}])
        request_mock.assert_called_once_with(
            record,
            endpoint="SearchCustomers",
            method="GET",
            params={"query": "0707654321"},
        )

    def test_request_converts_timeout_to_user_error(self):
        record = self.instance_model.create(
            {
                "name": "Timeout Error",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        with (
            patch(
                "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
                side_effect=TimeoutError("timed out"),
            ),
            self.assertRaises(UserError) as ctx,
        ):
            service._request(record)

        self.assertIn("Bonuscard API connection error", str(ctx.exception))

    def test_request_retries_on_transient_timeout_and_succeeds(self):
        record = self.instance_model.create(
            {
                "name": "Retry Timeout",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]

        response = MagicMock()
        response.read.return_value = b'{"success": true}'
        urlopen_context = MagicMock()
        urlopen_context.__enter__.return_value = response
        urlopen_context.__exit__.return_value = False

        with (
            patch(
                "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
                side_effect=[TimeoutError("timed out"), urlopen_context],
            ),
            patch("odoo.addons.bonuscard_odoo.models.bonuscard_api_service.time.sleep"),
        ):
            result = service._request(record)

        self.assertEqual(result, {"success": True})

    def test_request_rebuilds_request_object_on_http_retry(self):
        """Each retry builds a fresh Request so POST body is not consumed."""
        record = self.instance_model.create(
            {
                "name": "Retry HTTP",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        service = self.env["bonuscard.api.service"]
        payload = {"transactionIdentifier": "tx-123"}

        response = MagicMock()
        response.read.return_value = b'{"success": true}'
        urlopen_context = MagicMock()
        urlopen_context.__enter__.return_value = response
        urlopen_context.__exit__.return_value = False

        http_err = HTTPError(
            url="https://web.bonuscard.com/api/CancelPurchase",
            code=503,
            msg="Service Unavailable",
            hdrs={},
            fp=MagicMock(read=lambda: b""),
        )

        requests_created = []

        def track_request(*args, **kwargs):
            req = Request(*args, **kwargs)
            requests_created.append(req)
            return req

        with (
            patch(
                "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.Request",
                side_effect=track_request,
            ),
            patch(
                "odoo.addons.bonuscard_odoo.models.bonuscard_api_service.urlopen",
                side_effect=[http_err, urlopen_context],
            ) as mock_urlopen,
            patch("odoo.addons.bonuscard_odoo.models.bonuscard_api_service.time.sleep"),
        ):
            result = service._request(
                record,
                endpoint="CancelPurchase",
                method="POST",
                payload=payload,
            )

        self.assertEqual(result, {"success": True})
        self.assertEqual(len(requests_created), 2)
        self.assertIsNot(requests_created[0], requests_created[1])
        self.assertEqual(mock_urlopen.call_count, 2)

    def test_is_current_unsets_other_instances_in_same_company(self):
        company = self.env.company
        first = self.instance_model.create(
            {
                "name": "First",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "company_id": company.id,
                "is_current": True,
            }
        )
        second = self.instance_model.create(
            {
                "name": "Second",
                "api_base_url": "https://test.bonuscard.com/api/",
                "api_username": "demo-user2",
                "api_password": "demo-pass2",
                "company_id": company.id,
                "is_current": True,
            }
        )
        self.assertFalse(first.is_current)
        self.assertTrue(second.is_current)

    def test_archiving_current_instance_unsets_is_current(self):
        record = self.instance_model.create(
            {
                "name": "Archive Current",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        record.write({"active": False})
        self.assertFalse(record.is_current)

    def test_first_active_instance_auto_becomes_current(self):
        instances = self.instance_model.search([])
        instances.write({"active": False})
        record = self.instance_model.create(
            {
                "name": "Auto Current",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
            }
        )
        self.assertTrue(record.is_current)
        record.write({"active": False})

    def test_archiving_current_promotes_replacement(self):
        """When the current instance is archived and another active instance exists,
        the other instance is promoted to current."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        current = self.instance_model.create(
            {
                "name": "Current",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        other = self.instance_model.create(
            {
                "name": "Other",
                "api_base_url": "https://test.bonuscard.com/api/",
                "api_username": "demo-user2",
                "api_password": "demo-pass2",
            }
        )
        self.assertTrue(current.is_current)
        self.assertFalse(other.is_current)

        current.write({"active": False})

        self.assertFalse(current.is_current)
        self.assertTrue(other.is_current)
        other.write({"active": False})

    def test_unsetting_is_current_promotes_replacement(self):
        """write({"is_current": False}) on the current instance promotes another
        active instance to current."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        current = self.instance_model.create(
            {
                "name": "Current",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        other = self.instance_model.create(
            {
                "name": "Other",
                "api_base_url": "https://test.bonuscard.com/api/",
                "api_username": "demo-user2",
                "api_password": "demo-pass2",
            }
        )
        self.assertTrue(current.is_current)
        self.assertFalse(other.is_current)

        current.write({"is_current": False})

        self.assertFalse(current.is_current)
        self.assertTrue(other.is_current)
        current.write({"active": False})
        other.write({"active": False})

    def test_unsetting_is_current_raises_when_no_replacement(self):
        """write({"is_current": False}) on the only active instance raises ValidationError
        because there is no other connection to take over."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        solo = self.instance_model.create(
            {
                "name": "Solo",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "is_current": True,
            }
        )
        with self.assertRaises(ValidationError):
            solo.write({"is_current": False})
        # DB unchanged — solo is still active and current
        self.assertTrue(solo.active)
        self.assertTrue(solo.is_current)
        solo.write({"active": False})

    def test_reactivating_archived_instance_auto_becomes_current(self):
        """Re-activating an archived instance when the company has no current
        active connection makes it current automatically."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        instance = self.instance_model.create(
            {
                "name": "To Reactivate",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
            }
        )
        self.assertTrue(instance.is_current)

        # Archive — now the company has no active current connection
        instance.write({"active": False})
        self.assertFalse(instance.is_current)

        # Reactivate — must auto-become current again
        instance.write({"active": True})
        self.assertTrue(instance.is_current)
        instance.write({"active": False})

    # ------------------------------------------------------------------
    # _get_company_instance – connector selection logic
    # ------------------------------------------------------------------

    def test_get_company_instance_falls_back_to_active_non_current(self):
        """_get_company_instance returns the latest active instance even when
        no instance has is_current=True (e.g. after data migration)."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        company = self.env.company
        instance = self.instance_model.create(
            {
                "name": "Fallback Active",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "company_id": company.id,
            }
        )
        # Bypass enforcement to simulate a state without any marked-current instance
        instance.with_context(**{_CTX_SKIP_CURRENT_ENFORCEMENT: True}).write(
            {"is_current": False}
        )
        self.assertFalse(instance.is_current)

        service = self.env["bonuscard.api.service"]
        result = service._get_company_instance(company)
        self.assertEqual(result, instance)

    def test_get_company_instance_prefers_is_current_instance(self):
        """_get_company_instance returns the is_current=True instance rather
        than falling back to other active instances."""
        instances = self.instance_model.search([])
        instances.write({"active": False})
        company = self.env.company
        # Create the first instance — it auto-becomes current.
        non_current = self.instance_model.create(
            {
                "name": "Non-Current",
                "api_base_url": "https://test.bonuscard.com/api/",
                "api_username": "demo-user",
                "api_password": "demo-pass",
                "company_id": company.id,
                "is_current": True,
            }
        )
        # Creating a second instance with is_current=True unsets the first.
        current = self.instance_model.create(
            {
                "name": "Current",
                "api_base_url": "https://web.bonuscard.com/api/",
                "api_username": "demo-user2",
                "api_password": "demo-pass2",
                "company_id": company.id,
                "is_current": True,
            }
        )
        non_current.invalidate_recordset()
        self.assertFalse(non_current.is_current)
        self.assertTrue(current.is_current)

        service = self.env["bonuscard.api.service"]
        result = service._get_company_instance(company)
        self.assertEqual(result, current)
