from odoo import api, models
from odoo.exceptions import AccessError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.model
    def log_pending_bonuscard_from_pos(self, session_id, order_uuid, transaction_id):
        """Record a recovery reference without granting cashiers Sales access."""
        if (
            not self.env.user.has_group("point_of_sale.group_pos_user")
            or type(session_id) is not int
            or not isinstance(order_uuid, str)
            or not 0 < len(order_uuid) <= 64
            or not isinstance(transaction_id, str)
            or not 0 < len(transaction_id) <= 255
        ):
            raise AccessError(
                self.env._("Cannot record the pending Bonuscard transaction.")
            )
        session = self._get_pos_session_for_order_creation({"session_id": session_id})
        order = self.sudo().search(
            [
                ("pos_order_uuid", "=", order_uuid),
                ("pos_session_id", "=", session.id),
                ("company_id", "=", session.company_id.id),
                ("company_id", "in", self.env.companies.ids),
                ("user_id", "=", self.env.uid),
            ],
            limit=1,
        )
        if not order:
            raise AccessError(
                self.env._("Cannot record the pending Bonuscard transaction.")
            )

        order.message_post(
            body=self.env._(
                "Bonuscard transaction %(transaction)s is still pending after POS "
                "sale-order conversion. Finalization or cancellation could not be confirmed.",
                transaction=transaction_id,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True
