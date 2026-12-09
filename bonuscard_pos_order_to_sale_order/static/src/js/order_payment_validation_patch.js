/** @odoo-module **/

import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import "@pos_order_to_sale_order/app/utils/order_payment_validation.esm";
import { patch } from "@web/core/utils/patch";
import { settleSaleOrderBonuscard } from "./settle_sale_order_bonuscard";

/**
 * OCA pos_order_to_sale_order converts fully Customer Account payments into a
 * sale.order and never syncs a pos.order — so Bonuscard's preSyncAllOrders
 * Finalize never runs. After a *new* conversion, reuse the same post-payment
 * helper Bonuscard uses for normal paid POS orders.
 */
patch(OrderPaymentValidation.prototype, {
    async convertSaleOrderFromPos() {
        const order = this.order;
        const wasConverted = Boolean(order.uiState.saleOrderConverted);
        const result = await super.convertSaleOrderFromPos(...arguments);
        if (result && order.uiState.saleOrderConverted && !wasConverted) {
            await settleSaleOrderBonuscard(this.pos, order);
        }
        return result;
    },
});
