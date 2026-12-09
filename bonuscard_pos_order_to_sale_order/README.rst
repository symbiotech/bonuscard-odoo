========================================
Bonuscard POS Order To Sale Order Bridge
========================================

Companion module for ``bonuscard_odoo`` and ``pos_order_to_sale_order``.

``pos_order_to_sale_order`` can create a ``sale.order`` without syncing a
``pos.order``. Bonuscard normally finalizes in ``PosStore.preSyncAllOrders``,
which never runs on those paths.

This module reuses Bonuscard's ``_applyBonuscardAuditAfterPayment``
(FinalizePurchase, or release/Cancel when there is nothing to finalize) after:

* **Customer Account on validate** — patches
  ``OrderPaymentValidation.convertSaleOrderFromPos`` after a *new* successful
  conversion.
* **Actions → Create Sale Order** — wraps the shared create helper so Finalize
  runs *before* ``removeOrder`` (one-shot button and popup). Otherwise a pending
  ValidatePurchase would be Cancelled on cart delete.

Neither path starts ValidatePurchase by itself; they only Finalize/release when
a pending transaction already exists on the cart.

If Bonuscard settlement cannot be confirmed after conversion, the sales order
remains created and the cashier can continue. The bridge records the pending
transaction reference in an internal note on the sales order for investigation.
If the note cannot be saved, the cashier sees the reference to give to a manager.
There is no automatic retry or replay from the sales order.

Installation
============

The core Bonuscard addon does not require this bridge. On ``20.0``, use
the Odoo 20 port of ``pos_order_to_sale_order`` from
`symbiotech/pos#2 <https://github.com/symbiotech/pos/pull/2>`_. The
`test workflow <../.github/workflows/tests.yml>`_ pins the exact dependency
commit tested by Bonuscard. Check out that commit and include the directory
containing ``pos_order_to_sale_order`` in Odoo's addons path.

The bridge auto-installs when both ``bonuscard_odoo`` and
``pos_order_to_sale_order`` are installed.

When it activates
=================

* POS config has sale-order creation enabled (Customer Account on validate
  and/or Actions → Create Sale Order).
* Order has a Bonuscard partner / pending ValidatePurchase state as usual.

Cash, card, and mixed payments that sync a ``pos.order`` are unchanged (still
finalized via ``preSyncAllOrders``).

Out of scope
============

* Bonuscard audit fields on ``sale.order`` (v1 relies on the Bonuscard API
  finalize outcome; there is no synced ``pos.order`` for audit storage).
* Starting ValidatePurchase solely because Create Sale Order was pressed.
