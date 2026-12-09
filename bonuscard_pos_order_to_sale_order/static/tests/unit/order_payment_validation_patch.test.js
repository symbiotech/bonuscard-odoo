/** @odoo-module **/

import { describe, expect, test } from "@odoo/hoot";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import "@bonuscard_pos_order_to_sale_order/js/order_payment_validation_patch";

function makeValidation({ fail = false } = {}) {
    const calls = [];
    const order = {
        uuid: "bridge-order",
        session_id: { id: 1 },
        uiState: {},
        getPartner: () => ({ id: 1 }),
        getOrderlines: () => [],
    };
    const validation = Object.create(OrderPaymentValidation.prototype);
    validation.orderUuid = order.uuid;
    validation.handleValidationError = () => calls.push("error");
    validation.pos = {
        models: { "pos.order": { getBy: () => order } },
        config: {
            iface_create_sale_order_default: "confirmed",
            iface_create_confirmed_sale_order: true,
        },
        data: {
            async call() {
                calls.push("convert");
                if (fail) {
                    throw new Error("Conversion failed");
                }
                return { sale_order_id: 42 };
            },
        },
        removePendingOrder: () => calls.push("dequeue"),
        forgetConvertedOrderFromIndexedDB: async () => calls.push("forget"),
        _bonuscardPendingTransactionId: () => false,
        _applyBonuscardAuditAfterPayment: async (convertedOrder) => {
            expect(convertedOrder).toBe(order);
            expect(convertedOrder.uiState.saleOrderId).toBe(42);
            calls.push("audit");
        },
    };
    return { validation, order, calls };
}

describe("Bonuscard Customer Account conversion", () => {
    test("audits only the first successful Odoo 20 sale-order conversion", async () => {
        const { validation, calls } = makeValidation();
        expect(await validation.convertSaleOrderFromPos()).toBe(true);
        expect(await validation.convertSaleOrderFromPos()).toBe(true);
        expect(calls).toEqual(["convert", "dequeue", "forget", "audit"]);
    });

    test("does not audit or mark the POS order converted when the RPC fails", async () => {
        const { validation, order, calls } = makeValidation({ fail: true });
        expect(await validation.convertSaleOrderFromPos()).toBe(false);
        expect(order.uiState.saleOrderConverted).toBe(undefined);
        expect(calls).toEqual(["convert", "error"]);
    });
});
