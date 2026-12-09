from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon
from odoo.exceptions import AccessError
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestPendingBonuscard(TestPointOfSaleHttpCommon):
    def test_cashier_can_record_diagnostic_only_on_own_conversion(self):
        config = self.main_pos_config
        config.with_user(self.pos_user).open_ui()
        session = config.current_session_id
        partner = self.env["res.partner"].create({"name": "Bridge diagnostic customer"})
        order = (
            self.env["sale.order"]
            .sudo()
            .create(
                {
                    "partner_id": partner.id,
                    "user_id": self.pos_user.id,
                    "pos_session_id": session.id,
                    "pos_order_uuid": "bonuscard-diagnostic-test",
                }
            )
        )
        sale_orders = self.env["sale.order"].with_user(self.pos_user)
        self.assertFalse(sale_orders.has_access("read"))
        args = (session.id, order.pos_order_uuid, "bonuscard-reference")
        self.assertTrue(sale_orders.log_pending_bonuscard_from_pos(*args))
        note = order.message_ids.filtered(
            lambda message: "bonuscard-reference" in message.body
        )
        self.assertEqual(len(note), 1)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))

        order.user_id = self.env.ref("base.user_admin")
        with self.assertRaises(AccessError):
            sale_orders.log_pending_bonuscard_from_pos(*args)
