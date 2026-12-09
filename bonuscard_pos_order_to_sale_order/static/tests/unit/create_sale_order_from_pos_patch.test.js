/** @odoo-module **/

import { describe, expect, test } from "@odoo/hoot";
import { createSaleOrderFromPosWithBonuscardAudit } from "@bonuscard_pos_order_to_sale_order/js/create_sale_order_from_pos_patch";
import { patchTranslations } from "@web/../tests/web_test_helpers";

patchTranslations({});

function makeConversion({ fail = false, pending = false, logFails = false } = {}) {
    const calls = [];
    const warnings = [];
    const order = {
        uuid: "bridge-order",
        session_id: { id: 1 },
        getPartner: () => ({ id: 1 }),
        getOrderlines: () => [],
    };
    const pos = {
        getOrder: () => order,
        _bonuscardPendingTransactionId: () => pending && "pending-transaction",
        data: {
            async call(model, method, args) {
                expect([model, method]).toEqual(["sale.order", "log_pending_bonuscard_from_pos"]);
                expect(args).toEqual([1, order.uuid, "pending-transaction"]);
                calls.push("diagnostic");
                if (logFails) {
                    throw new Error("Logging failed");
                }
                return true;
            },
        },
        notification: {
            add(message) {
                warnings.push(message);
            },
        },
        _applyBonuscardAuditAfterPayment: async (convertedOrder) => {
            expect(convertedOrder).toBe(order);
            calls.push("audit");
        },
        removeOrder: (removedOrder) => {
            expect(removedOrder).toBe(order);
            calls.push("remove");
        },
        addNewOrder: () => calls.push("new"),
    };
    const orm = {
        async call(model, method, [data, state]) {
            expect(model).toBe("sale.order");
            expect(method).toBe("create_order_from_pos");
            expect(data.uuid).toBe(order.uuid);
            calls.push(state);
            if (fail) {
                throw new Error("Creation failed");
            }
        },
    };
    const ui = { block() {}, unblock() {} };
    return { pos, orm, ui, calls, warnings };
}

describe("Bonuscard Actions → Create Sale Order", () => {
    test("audits after the Odoo 20 creation RPC and before cart removal", async () => {
        const { pos, orm, ui, calls } = makeConversion();
        await createSaleOrderFromPosWithBonuscardAudit(pos, orm, ui, "confirmed");
        expect(calls).toEqual(["confirmed", "audit", "remove", "new"]);
    });

    test("leaves the cart and pending transaction alone when creation fails", async () => {
        const { pos, orm, ui, calls } = makeConversion({ fail: true });
        await expect(createSaleOrderFromPosWithBonuscardAudit(pos, orm, ui, "draft"))
            .rejects.toThrow("Creation failed");
        expect(calls).toEqual(["draft"]);
    });

    test("records the pending transaction before clearing the converted cart", async () => {
        const { pos, orm, ui, calls, warnings } = makeConversion({ pending: true });
        await createSaleOrderFromPosWithBonuscardAudit(pos, orm, ui, "confirmed");
        expect(calls).toEqual(["confirmed", "audit", "diagnostic", "remove", "new"]);
        expect(warnings[0].includes("sales order chatter")).toBe(true);
    });

    test("lets the cashier move on and displays the reference if logging fails", async () => {
        const { pos, orm, ui, calls, warnings } = makeConversion({
            pending: true,
            logFails: true,
        });
        await createSaleOrderFromPosWithBonuscardAudit(pos, orm, ui, "confirmed");
        expect(calls).toEqual(["confirmed", "audit", "diagnostic", "remove", "new"]);
        expect(warnings[0].includes("pending-transaction")).toBe(true);
    });

    test("can audit a converted order without removing it", async () => {
        const { pos, orm, ui, calls } = makeConversion();
        await createSaleOrderFromPosWithBonuscardAudit(pos, orm, ui, "invoiced", {
            removeOrder: false,
        });
        expect(calls).toEqual(["invoiced", "audit"]);
    });
});
