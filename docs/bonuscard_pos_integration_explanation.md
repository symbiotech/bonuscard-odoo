# Bonuscard POS Integration

This document explains how the Bonuscard POS integration works in the `bonuscard_odoo` module.

## Diagram file
- `docs/bonuscard_pos_integration_diagram.mmd`

## Integration steps

1. Customer selected in POS
   - `bonuscard_odoo/static/src/app/bonuscard_pos.js` extends `PosStore.setPartnerToCurrentOrder`
   - `bonuscard_odoo/static/src/app/bonuscard_partner_import_patch.js` extends the POS customer list so Enter falls back to `res.partner.import_partner_from_bonuscard_for_pos` when local search finds no match
   - `bonuscard_odoo/static/src/app/bonuscard_partner_search_patch.js` extends POS customer search to include Bonuscard recruitment code and internal id (including app barcode decode) alongside the standard Odoo fields (phone search is already provided by Odoo POS)
   - POS import links a Bonuscard customer when the query matches recruitment code, internal id, app member barcode (`999000` + padded id + EAN check), phone (national / trunk-0 / E.164 equivalent), or email; short fuzzy single API hits (e.g. `0724`) are rejected
   - Calls `res.partner.get_bonuscard_status_for_pos` to resolve Bonuscard status **unless** the partner already has status `linked` or `not_found` (cached from a prior lookup or the bulk prefetch job)
   - The backend searches Bonuscard using customer phone, email, or name
   - The partner record is updated with `bonuscard_status` and `bonuscard_recruitment_code`
   - Status badges are rendered by `bonuscard_partner_line.xml`; status changes trigger POS notifications (success for `linked`, warnings for `not_found`/`ambiguous`, danger for `error`)

2. Manual partner registration
   - If the lookup returns `not_found`, registration is available from two entry points:
     - Partner form: **Register to Bonuscard** button (`res.partner.action_register_to_bonuscard`)
     - POS partner list: **Register with Bonuscard** dropdown item (`bonuscard_partner_line_extension.xml` via `BonuscardRegistrationService`)
   - `action_register_to_bonuscard` re-checks the partner against Bonuscard before registering
   - If still not found, it calls `RegisterCustomer`, writes the returned `recruitmentCode`, and links the partner
   - After POS registration, `BonuscardRegistrationService` refreshes partner status in the POS session
   - Error handling: `BonuscardRegistrationService._extractErrorMessage` extracts detailed error messages from backend exceptions to show meaningful notifications to the cashier (e.g., "Partner must have a phone number to register with Bonuscard." instead of a generic "Odoo Server Error")

3. Activate discount code (POS Actions)
   - The POS **Actions** modal includes a **Bonuscard** button (same control-buttons grid as loyalty’s Enter Code; no `pos_loyalty` dependency)
   - Cashier enters a code via `TextInputPopup`; `PosStore.activateBonuscardDiscountCode` requires a selected customer (backend resolves recruitment code on the partner or commercial partner)
   - Calls `bonuscard.api.service.activate_discount_code_for_pos` → Bonuscard `ActivateDiscountCode`
   - On success: show API message and re-run `_validateBonuscardPurchaseForOrder`
   - On Bonuscard error code 5 (not eligible for pre-registration): silently append the code to `order.bonuscard_pending_codes` (deduped) and re-validate so the code is sent in the `codes` array on `ValidatePurchase` — no cashier notification for this technical path (a discount success toast may still appear if re-validate applies a discount)
   - After the activate RPC returns, the POS re-checks that the same order and partner are still selected; if not, it skips stash/re-validate (and warns) so a mid-request order switch cannot update the wrong cart
   - Other activate errors are shown as sticky danger notifications (persist until dismissed) without stashing the code
   - Bonuscard API message language follows the cashier's Odoo language via ``BC-Culture`` when supported (otherwise the connection **API Culture** fallback)
   - API ``messages`` entries that are structured objects are reduced to their human-readable ``message`` text before display (never dump ``kind`` / ``typeClass`` / ``fadeOut``)
   - Pending codes stay on the order and are resent on every Validate (including `pay()`) and on Finalize until Finalize succeeds; they are also cleared on cancel / purchase-state clears and on Bonuscard business errors that reject the codes

4. Continuous purchase validation
   - `_validateBonuscardPurchaseForOrder` is called in multiple situations:
     - Immediately after partner selection, if `bonuscard_status` resolves to `linked`
     - When a product line is added via `addLineToOrder` and the partner has a `bonuscard_recruitment_code`
     - When a line quantity or price is edited via `OrderSummary._setValue` / `updateQuantityNumber`
     - As a final guard in `PosStore.pay()` whenever the partner has a `bonuscard_recruitment_code`
   - Each call builds `orderLines` from products marked `in_catalog` on `product.product`, with `qty > 0`, `price_unit > 0`, and a barcode or article number
   - Calls `bonuscard.api.service.validate_purchase_for_pos`, including any `order.bonuscard_pending_codes`
   - Stores `order.bonuscard_transaction_id`, `order.bonuscard_checkout_items`, and `order.bonuscard_partner_id`
   - Clears `bonuscard_needs_validation` on successful validation
   - Keeps `bonuscard_pending_codes` after a successful Validate so later Validates and Finalize can send the same `codes` (Finalize must match the last Validate). Clears them after Finalize succeeds, on cancel / purchase-state clears, or after a Bonuscard business error response (`errorCode` set, excluding customer-lock / error code 2 — so rejected codes are not resent). Precondition failures, service-unavailable payloads without `errorCode`, transport/RPC exceptions, and lock errors keep pending codes for retry. Lock recovery clears transaction state but preserves pending codes for the retry Validate. Stale discarded concurrent results also keep codes until a final outcome
   - If discounts are returned (`totalDiscount > 0`), they are applied automatically to the order via `_applyBonuscardDiscountsToOrder` — as percentage discounts on matched order lines, or as separate discount lines using the POS discount product when partial coverage remains; when no POS discount product is configured, partial coverage is applied as a proportional line discount instead
   - If the POS discount product is not configured, the cashier sees a warning; proportional discounts can still apply to matched lines, but discounts that cannot be matched to a line may not apply
   - The POS generates the `transactionIdentifier` client-side (GUID without dashes) before the first validation, so concurrent validations (e.g. add product, then immediately edit quantity) all send the same identifier — this prevents Bonuscard error 2 (customer locked) caused by a racing request arriving without an identifier
   - Concurrent calls are guarded by a version counter; stale results are discarded, but their `transactionIdentifier` is still stored so the lock can always be cancelled
   - Previous discounts are cleared (`_clearAppliedBonuscardDiscounts`) before each new validation
   - On Bonuscard error code 2 (customer locked), the POS cancels the current or any other order's pending transaction for the same partner (including already paid orders) and retries validation once
   - When the cart has no Bonuscard catalog lines, no `ValidatePurchase` call is made; if a pending transaction already exists from earlier catalog lines, it is cancelled
   - Validation failures (business or transport) show sticky warnings that persist until the cashier dismisses them

5. Payment confirmation
   - `PosStore.preSyncAllOrders()` finalizes or cancels the pending Bonuscard transaction **before** the paid order is synced to the backend, so audit fields such as `bonuscard_finalized_at` are included in the first `sync_from_ui` payload
   - When checkout items exist (including zero-discount validations for accumulation programs), it calls `bonuscard.api.service.finalize_purchase_for_pos` to register the purchase with Bonuscard
   - This sends the stored `transactionIdentifier`, `checkoutItems`, and `bonuscard_pending_codes` (same codes as the last Validate) to Bonuscard
   - Finalization is retried once on failure; on success the POS clears runtime transaction fields (`bonuscard_transaction_id`, `_bonuscardCandidateTxId`, `bonuscard_checkout_items`, `bonuscard_pending_codes`) via `_clearBonuscardRuntimeTransactionState`
   - If there is a pending transaction but no checkout items to finalize (e.g. the cart ended up with no `in_catalog` products), the POS cancels the pending transaction after payment instead of leaving the customer locked; cancel failure is logged and shown as a sticky warning
   - Post-payment cancel paths (skip and finalize-failure fallback) use `preserveOrderLines: true` so already-paid Bonuscard discount lines are not removed before sync; only runtime transaction identifiers are cleared
   - If finalization fails after payment, the POS attempts cancel as a fallback before showing a sticky warning
   - If the cancel fallback succeeds, the transaction fields are cleared and the backend audit state is stored as `failed`
   - If finalization and the cancel fallback both fail, the transaction fields are kept and a sticky warning is shown so the loyalty lock can be recovered manually
   - With the [companion bridge](../bonuscard_pos_order_to_sale_order/README.rst), Customer Account conversions settle the pending transaction after a new successful `OrderPaymentValidation.convertSaleOrderFromPos()` call, before Odoo shows the Feedback Screen. Actions → Create Sale Order settles it after creation and before removing the cart. Both paths reuse `_applyBonuscardAuditAfterPayment` without starting a new validation.
   - If the conversion succeeded but settlement is still pending, the bridge records the transaction reference in an internal note on the sales order. If recording fails, it displays the reference to the cashier instead. It does not retry the sale or block the register.

6. Cancel or rollback flows
   - `PosStore.onClickBackButton()` (only when the router's `currentScreen()` is `"PaymentScreen"`), `onDeleteOrder()`, `closePos()`, `addNewOrder()`, and `setOrder()` cancel pending Bonuscard transactions on the order being left behind.
   - `setPartnerToCurrentOrder` cancels an open transaction **before** changing the partner; if cancel fails, the partner change is blocked to avoid orphaning the Bonuscard lock
   - All cancel paths call `bonuscard.api.service.cancel_purchase_for_pos`
   - Pre-payment cancel paths clear the full local Bonuscard purchase state, including discount lines (`_clearBonuscardPurchaseState`)
   - Post-payment cancel paths in `preSyncAllOrders` clear only runtime transaction identifiers and keep paid order lines intact (`preserveOrderLines: true`)
   - `closePos` and `onDeleteOrder` retry cancel once; local transaction state is cleared only after a successful cancel
   - After cancel failure (including after the single retry), cashier-facing sticky warnings are shown:
     - **Partner change** (`setPartnerToCurrentOrder`): blocked; current customer and transaction state are kept
     - **Order deletion** (`onDeleteOrder`): blocked; the order is kept so cancellation can be retried
     - **POS close** (`closePos`): close continues, but transaction state is kept locally and the cashier is warned the Bonuscard lock may remain until it expires
   - `PosOrder.removeOrderline` clears `bonuscard_checkout_items` and sets `bonuscard_needs_validation` so the next action re-validates
   - `PosOrderline.setQuantity` and `PosOrderline.delete` also set `bonuscard_needs_validation` when called outside of the discount-application cycle

## Backend components

- `bonuscard.connector.instance`
  - Stores Bonuscard API URL, credentials, culture, and timeout
  - One connection per company is selected via the **Use for Bonuscard API** (`is_current`) flag
  - Used by all Bonuscard API requests

- `bonuscard.api.service`
  - Abstract model that performs HTTP calls to Bonuscard
  - Implements `activate_discount_code_for_pos`, `validate_purchase_for_pos`, `finalize_purchase_for_pos`, and `cancel_purchase_for_pos`
  - `validate_purchase_for_pos` / `finalize_purchase_for_pos` accept optional purchase-time `codes`
  - Handles error mapping and non-blocking POS responses

- `res.partner` extension
  - Adds fields:
    - `bonuscard_recruitment_code`
    - `bonuscard_internal_id`
    - `bonuscard_status`
    - `bonuscard_last_synced_at`
    - `bonuscard_last_lookup_note`
  - Implements search/match logic and status synchronization
  - When status is written for a contact, the same status is also written to its commercial partner if both share the same phone number
  - `_filter_bonuscard_customers_for_pos_query` accepts recruitment-code, internal-id, app-barcode, phone (national / trunk-0 / E.164 equivalent via `_phones_equivalent`), or email matches for POS import; short fuzzy single API hits are rejected
  - Adds `action_register_to_bonuscard`, `action_refresh_bonuscard_status`, and `action_clear_bonuscard_link`
  - Adds `import_partner_from_bonuscard_for_pos` to create or link an Odoo partner from Bonuscard when POS search finds no local match; requires a recruitment-code, internal-id/app-barcode, phone, or email match on the Bonuscard API result (app barcodes also retry SearchCustomers with the extracted id). It returns the partner and related fiscal position through the POS data serializers.
  - Adds `action_bulk_prefetch_bonuscard_status` to prefetch linking in batches (used by the cron job and the connection form button)

- `product.product` extension
  - Adds `bonuscard_catalog_status` (`not_set`, `in_catalog`, `not_in_catalog`)
  - Products marked `in_catalog` must have a barcode or article number
    (`default_code` / internal reference)
  - Only `in_catalog` products are sent to Bonuscard from POS
  - Bulk list actions and CSV import can maintain catalog membership manually
  - **Automatic probe on create**: when catalog probe is enabled on the
    connection, manually created products with a barcode or article number and
    status **Not Set** are probed in the background after save (CSV import and
    module install are skipped). The same probe runs when a barcode or article
    number is added or changed later on a **Not Set** product
  - **Check Bonuscard Catalog** (managers only) probes catalog membership via
    `ValidatePurchase` using the dedicated test customer on the connection.
    `not_in_catalog` is set when Bonuscard rejects the probed product. Without an
    unlock/anchor EAN this happens when Bonuscard returns no `transactionIdentifier`
    and a "No valid products found…" message (transaction auto-cancelled). When
    `catalog_probe_unlock_ean` is configured, the probed product and anchor EAN are
    sent together: Bonuscard may still return a `transactionIdentifier`, but
    membership is determined from `checkoutItems`—the probed EAN must appear on a
    line enriched with Bonuscard catalog metadata (`identifier`, `articleNumber`, or
    `description`). Anchor-only recognition or a bare `transactionIdentifier` without
    that enrichment means `not_in_catalog`. Other responses without a transaction
    identifier leave the status `unchanged`.
    Bulk probes cancel each open transaction before probing the next product so
    the probe customer is not locked (Bonuscard API error code 2). Configure
    `catalog_probe_unlock_ean` with a barcode known to exist in Bonuscard: unknown
    products are then probed in the same ValidatePurchase call as that anchor EAN,
    which keeps a cancellable transaction open. Without an unlock EAN, a short
    release cycle runs after unknown-product probes using the last in-catalog EAN
    discovered in the batch.
  - Adds `bonuscard_catalog_probe_note` with the last probe message
  - Form editing on **Inventory > Products** (single-variant setups), **Product
    Variants**, and the POS **Edit Product** modal for Bonuscard users
  - POS product grid shows a Bonuscard mark icon on tiles marked
    **In Bonuscard Catalog**
  - POS product info popup (long-press on a product tile) displays catalog
    status for single-variant products
  - Used when Odoo **Product Variants** are enabled (variant list/form UI)

- `bonuscard.connector.instance` catalog probe settings (managers only)
  - `catalog_probe_customer_identifier`, `catalog_probe_price` (default 100),
    `catalog_probe_batch_size`, `catalog_probe_unlock_ean`, and `catalog_probe_active`
  - Daily cron probes never-scanned products (`not_set` with barcode/article)
  - Manual **Run Catalog Probe** on the connection form uses the same scope as cron
  - New manual product creates trigger the same probe after save when catalog probe
    is enabled (background, same connection settings). Adding or changing a barcode
    or article number on a **Not Set** product triggers it as well

- `product.template` extension
  - Mirrors catalog status from the single underlying variant for list visibility
  - Writable on template forms (inverse writes the single variant) for Bonuscard
    users when the product has exactly one variant
  - List columns on **Inventory > Products** for all Bonuscard users; catalog
    status uses color-coded badges (green/red/grey) on both **Products** and
    **Product Variants** lists; search filters on the Products list stay hidden
    for users with the Product Variants group (use **Product Variants** filters
    when variants are enabled)
  - Refuses template-level bulk updates when a template does not have exactly
    one variant (form actions and field edits work for single-variant products
    even when Product Variants are enabled)

- `pos.order` extension
  - Adds audit fields: `bonuscard_state`, `bonuscard_transaction_identifier`,
    `bonuscard_validated_at`, `bonuscard_finalized_at`, `bonuscard_last_error_message`
  - `_process_order` maps audit values from the POS UI payload onto the backend
    record when the order is synced
  - List/form/search views on **Point of Sale > Orders** expose the audit fields
    and filters (Finalized, Validated, Skipped, Failed, Not applicable); the
    order form uses a dedicated **Bonuscard** tab, and the list view can show
    an optional **Bonuscard** status badge column

## Important state tracked in POS

- `order.bonuscard_partner_id`
- `order.bonuscard_transaction_id`
- `order.bonuscard_checkout_items`
- `order.bonuscard_needs_validation` — set when lines change; cleared after a successful validation

- `order._bonuscardCandidateTxId` — client-generated transaction identifier not yet confirmed by a successful validation; included in cancel paths so a sent-but-unconfirmed ID is not lost before Bonuscard confirms it

These fields ensure the POS finalizes or cancels the exact Bonuscard transaction that was validated before payment, and re-validates when the order content changes.

## Bonuscard audit state stored on POS orders (backend)

For reporting and audit in Odoo, the integration also persists a lightweight
status on the resulting `pos.order`:

- `pos.order.bonuscard_state` — `not_applicable`, `skipped`, `validated`, `finalized`, `failed`
- `pos.order.bonuscard_transaction_identifier`
- `pos.order.bonuscard_validated_at`
- `pos.order.bonuscard_finalized_at`
- `pos.order.bonuscard_last_error_message`

The POS frontend includes these keys in `PosOrder.serializeForORM()`, and
`pos.order._process_order` maps them onto the backend record when the order is
synced. Post-payment Bonuscard finalize/cancel runs in `preSyncAllOrders` so
`bonuscard_state`, `bonuscard_finalized_at`, and related audit values are
present before the first paid-order sync. Post-payment release keeps paid
discount lines intact; pre-payment cancel still clears discounts via
`_clearBonuscardPurchaseState`. Runtime Bonuscard transaction fields on the POS
order are still cleared after finalize/cancel, but the persisted audit fields
remain on `pos.order` for reporting.
