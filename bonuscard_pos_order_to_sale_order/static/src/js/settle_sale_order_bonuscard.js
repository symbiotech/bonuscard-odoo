/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";

export async function settleSaleOrderBonuscard(pos, order) {
    await pos._applyBonuscardAuditAfterPayment(order);
    const transactionId = pos._bonuscardPendingTransactionId(order);
    if (!transactionId) {
        return;
    }

    let saved = false;
    try {
        saved = await pos.data.call("sale.order", "log_pending_bonuscard_from_pos", [
            order.session_id.id,
            order.uuid,
            transactionId,
        ]);
    } catch {
        // The sale already exists. Do not retry creation if logging fails.
    }
    const message = saved
        ? _t(
              "Sales order created. Bonuscard is still pending. The transaction reference was saved in the sales order chatter."
          )
        : _t(
              "Sales order created. Bonuscard is still pending, and its reference could not be saved. Give this transaction reference to a manager: %s",
              transactionId
          );
    pos.notification.add(message, { type: "warning", sticky: true });
}
