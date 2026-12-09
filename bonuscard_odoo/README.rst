===================
Bonuscard Connector
===================

Bonuscard Connector adds a configurable connection layer between Odoo and the
Bonuscard API for POS-oriented loyalty and discount workflows.

Overview
========

This addon provides:

* Company-specific Bonuscard connections with Basic-auth credentials
* POS customer lookup and partner status synchronization
* Purchase lifecycle integration (validate, finalize, cancel)
* Reusable backend service methods for Bonuscard API calls

Features
========

* Connection model with API base URL, Basic-auth credentials, culture, timeout, and diagnostics
* Reusable service layer for Bonuscard HTTP requests and response error handling
* Test Connection server action from the form view
* Security groups (Bonuscard User, Bonuscard Manager) and ACLs; admin is assigned Manager by default
* Customer lookup by phone, email, and name when a customer is selected in POS
* POS import of Bonuscard customers when local partner search finds no match (recruitment code, internal id, app member barcode, phone including national/trunk-0 vs E.164, or email; short fuzzy API hits are rejected)
* POS customer search by Bonuscard recruitment code, internal id, and app member barcode
* Partner status fields and sync controls on ``res.partner``
* POS badge for Bonuscard status on the partner-selection screen
* Smart button for one-click Bonuscard status checks from the partner form
* Manual customer registration from the partner form or POS partner list when lookup returns ``not_found``
* Activate discount codes from the POS Actions menu (``ActivateDiscountCode``), with purchase-time fallback when a code cannot be pre-registered
* Automatic discount application in POS after validation
* Bonuscard audit fields stored on POS orders (validated/finalized/skipped/failed), even when discount is 0
* Optional POS-to-Sales bridge to settle a pending Bonuscard transaction after successful sale-order conversion
* Product catalog status on ``product.product`` to control which lines are sent to Bonuscard
* Bulk list actions to mark products as in or not in the Bonuscard catalog
* Scheduled + manual bulk prefetch of Bonuscard customer links (phone → email → optional name fallback) to reduce POS lookup requests

Installation
============

This branch targets Odoo 20.0. Use the ``19.0`` branch for Odoo 19.
The optional POS-to-Sales bridge requires the Odoo 20 port of
``pos_order_to_sale_order``. See the companion README for the dependency revision.

1. Add this repository to your Odoo addons path.
2. Restart Odoo and update the module list.
3. Install **Bonuscard Connector** from Apps.

Configuration
=============

1. Go to **Bonuscard > Connections**.
2. Create a connection record with API URL, username, password, and culture
   (culture is the fallback for Bonuscard message language; supported user
   languages are preferred automatically via ``BC-Culture``).
3. Optionally set the test API base URL to ``https://test.bonuscard.com/api/``.
4. Click **Test Connection** (calls ``SearchCustomers`` with a probe query to verify URL and credentials).
5. In **Point of Sale > Configuration > Settings**, configure a **Discount Product**.
   Bonuscard discounts that cannot be applied as line percentages are added as
   separate discount lines using this product.
6. (Optional) Configure the bulk prefetch on the connection record:

   - **Bonuscard > Connections** → open a connection → **Bulk Prefetch**
   - Enable/disable the job
   - TTL (hours) to avoid re-querying recently synced partners
   - Batch size per run
   - Optional name fallback (only used when phone and email are missing)
7. Mark Bonuscard catalog products:

   **When Product Variants are disabled** (default for many POS setups), use
   **Inventory > Products**:

   - Select products in the list and run **Mark as Bonuscard Catalog** /
     **Mark as Not in Bonuscard Catalog**
   - Optional columns: enable **Bonuscard Catalog** and **Bonuscard Catalog
     Updated** from the list column picker; catalog status appears as a
     color-coded badge (green = in catalog, red = not in catalog, grey = not set)

   **When Product Variants are enabled**, use **Inventory > Products > Product
   Variants**:

   - Open a variant form and set **Bonuscard Catalog** to ``In Bonuscard Catalog``
   - Or use the same list actions on the Product Variants list

   Bonuscard catalog filters are available on both the **Products** list and
   the **Product Variants** list. On **Products**, a template matches when at
   least one of its variants has the selected catalog status.

   **From product forms** (backend or POS **Edit Product** modal), Bonuscard
   users can set **Bonuscard Catalog** directly on the form when the product has
   exactly one variant (including on the main product form even when Product
   Variants are enabled).

   In both cases you can also import from CSV with columns ``barcode`` (or
   ``default_code``) and ``bonuscard_catalog_status``

8. Configure catalog probe (optional, managers only):

   **Bonuscard > Connections** → open the current connection:

   - Set **Catalog Probe Customer** to your dedicated Bonuscard test customer
     identifier (recruitment code, phone, email, etc.)
   - Adjust **Catalog Probe Price** (default ``100``) and **Catalog Probe Batch Size**
   - Enable/disable the daily catalog probe cron

   Probe never-scanned products manually:

   - **Inventory > Products** or **Product Variants**: select products and run
     **Check Bonuscard Catalog**
   - Or use **Check Bonuscard Catalog** on a product form

   The scheduled job probes products with catalog status **Not Set** that have a
   barcode or article number. New products created manually in Odoo are probed
   automatically after save when catalog probe is enabled (imports are excluded).
   The same applies when a barcode or article number is added or changed later on
   a product that is still **Not Set**. Each product is checked individually via
    ``ValidatePurchase``. A product is **in catalog** only when Bonuscard returns
    the probed EAN on an enriched ``checkoutItems`` line (catalog metadata such as
    ``identifier`` or ``description``). Unknown products are detected when that
    enrichment is missing, when only an unlock/anchor EAN is recognized, or when
    Bonuscard returns the ``No valid products found...`` message (transaction auto-cancelled).
    Other responses without a ``transactionIdentifier`` leave the status unchanged. Recognized products trigger
    ``CancelPurchase`` so the probe customer is not left locked.

Usage
=====

Step-by-step tutorials with screenshots (English and Swedish):

* Cashiers: `POS cashier guide <https://github.com/symbiotech/bonuscard-odoo/blob/19.0/docs/tutorials/en/pos-cashier.md>`_ / `Kassa-guide <https://github.com/symbiotech/bonuscard-odoo/blob/19.0/docs/tutorials/sv/pos-kassor.md>`_
* Managers: `Manager guide <https://github.com/symbiotech/bonuscard-odoo/blob/19.0/docs/tutorials/en/pos-manager.md>`_ / `Administratörsguide <https://github.com/symbiotech/bonuscard-odoo/blob/19.0/docs/tutorials/sv/pos-admin.md>`_

See `docs/tutorials/README.md <https://github.com/symbiotech/bonuscard-odoo/blob/19.0/docs/tutorials/README.md>`_ for the full tutorial index.

Product Catalog in POS
----------------------

Only product variants marked **In Bonuscard Catalog** are included in
``ValidatePurchase``. Other lines are sold normally and ignored by Bonuscard.
Products without a barcode or article number (internal reference /
``default_code``) cannot be marked as in the catalog. On the POS product
grid, catalog products show a small Bonuscard mark (pink ``B`` icon) on the
tile. The POS product info popup (long-press a product tile) shows the
current Bonuscard catalog status for single-variant products.

Customer Lookup in POS
----------------------

The POS customer list can be filtered by Bonuscard recruitment code in addition
to the standard Odoo search fields (name, phone, email, address, etc.). Press
Enter or scroll to load more matches from the server when the customer is not
in the initial POS session data.

When a cashier selects a customer in Point of Sale, the addon calls
``SearchCustomers`` using phone, email, and name — unless the partner already
has status ``linked`` or ``not_found`` (cached from a previous lookup). Exact
matches prefer phone and email; name is used only when neither side has phone
or email details. The result is written back to the partner and shown as a
badge in the partner list.
Use **Check Bonuscard** on the partner form to force a fresh lookup.

If the customer is not found in the local Odoo partner search, pressing Enter
in the POS customer list also queries Bonuscard. Import only proceeds when the
search query matches the Bonuscard recruitment code, internal id, app member
barcode, phone, or email on an API result. App barcodes are EAN-13 values of the
form ``999000`` + zero-padded internal id + check digit (e.g. ``9990009763581``
for id ``976358``); when SearchCustomers does not accept the barcode directly,
the addon retries with the extracted id. Phone matching compares digits and
treats national numbers (with or without a leading trunk ``0``) as the same as
the E.164 form returned by Bonuscard (e.g. ``777733331`` / ``0777733331`` vs
``+46777733331``); short fuzzy single hits such as ``0724`` are still rejected.
When a match is accepted, the addon creates or links an Odoo partner from the
Bonuscard customer data and adds it to the POS session.

Bulk Prefetch (Reduce POS Lookups)
---------------------------------

Bonuscard customer linking can be prefetched in the background so that most POS
partner selections already have a cached ``bonuscard_status`` of ``linked`` or
``not_found``.

- Scheduled job: runs daily by default and only processes partners **never scanned before** (see the module cron entry).
- Manual run: **Bonuscard > Connections** → open a connection → **Run Bulk Prefetch** (same scope as the cron).
- Manual refresh: **Bonuscard > Connections** → open a connection → **Refresh Bulk Prefetch** (re-checks already-scanned partners older than TTL).

Term order is phone → email → (optional) name. Name fallback is constrained to
cases where both the partner and the Bonuscard customer have no phone/email.

Customer Registration
---------------------

When lookup returns ``not_found``, registration is available from:

* The partner form: **Register to Bonuscard**
* The POS partner list: **Register with Bonuscard** in the partner row menu

Both paths call ``action_register_to_bonuscard``, which re-checks Bonuscard
first, registers by phone if still missing, then stores the returned recruitment
code. A phone number is required.

Activate Discount Code in POS
-----------------------------

With a customer on the order, open the POS **Actions** menu and choose
**Bonuscard**. Enter the discount code to call ``ActivateDiscountCode``.
The backend resolves the Bonuscard recruitment code on the selected partner
or its commercial partner.

* On success, the code is pre-registered on the customer and the cart is
  re-validated so matching discounts can apply.
* If Bonuscard returns error code 5 (code not eligible for pre-registration),
  the code is stashed silently (no cashier message) and resent in the ``codes``
  array on every ``ValidatePurchase`` (including payment re-validate) and on
  ``FinalizePurchase``, so Finalize matches the last Validate. A success toast
  may still appear if re-validation applies a discount.
* Pending purchase-time codes are cleared after Finalize succeeds, after a
  Bonuscard business error (``errorCode`` set, excluding customer lock), or
  when runtime/purchase Bonuscard state is cleared (cancel, partner change).
  Precondition / service-unavailable responses and transport/RPC failures keep
  the codes for retry.
* If the order or customer changes while activation is in flight, the POS does
  not update the wrong cart.

Partner Form Controls
---------------------

The Bonuscard tab on ``res.partner`` shows status, recruitment code, internal
ID, last sync time, and lookup notes. **Check Bonuscard** refreshes status;
**Reset Bonuscard Status** clears the link; **Register to Bonuscard** appears
when status is ``not_found``.

Purchase Lifecycle
------------------

The POS integration supports:

* ``ValidatePurchase`` before payment and after order changes
* ``FinalizePurchase`` during ``preSyncAllOrders``, immediately before the
  paid order is synced to the backend (retried once on failure)
* ``CancelPurchase`` when the order is aborted, the customer is changed, the
  order is deleted, or the POS session is closed

With the optional bridge installed, Customer Account and Actions → Create Sale
Order conversions finalize or release an already-pending Bonuscard transaction
after a successful conversion. They do not start a new Bonuscard validation.
If settlement remains pending, the bridge records the transaction reference
on the sales order for investigation and lets the cashier continue.

``FinalizePurchase`` runs in ``preSyncAllOrders`` so Bonuscard audit fields
(``bonuscard_state``, ``bonuscard_finalized_at``, and related values) are
included in the first ``sync_from_ui`` payload. Local runtime transaction
fields are cleared only after Bonuscard confirms finalization. If finalization
still fails, payment remains complete but a sticky warning is shown; a cancel
fallback may run while keeping already-paid discount lines intact.

Pre-payment cancel paths clear the full local Bonuscard purchase state,
including discount lines. Post-payment cancel paths (skip or finalize-failure
fallback) clear only runtime transaction identifiers so synced order totals stay
correct.

Cancel requests are retried once on ``onDeleteOrder`` and ``closePos``. Local
transaction fields are cleared only after Bonuscard confirms cancellation.
If cancel still fails:

* Changing the customer is blocked while a transaction is pending.
* Deleting the order is blocked so the cashier can retry cancellation.
* Closing the POS shows a warning and may leave the Bonuscard lock active
  until it expires on the Bonuscard side.

Only order lines with a barcode or article number and a positive unit price are
sent to Bonuscard. Returned discounts are applied as line percentages or as
separate discount lines (requires the POS discount product above).

POS Order Reporting
-------------------

After payment, Bonuscard audit fields are stored on the synced ``pos.order``
record (state, transaction identifier, validated/finalized timestamps, and last
error message). Open **Point of Sale > Orders** to review them; enable the
optional **Bonuscard** column for a status badge in the list, or open an
order's **Bonuscard** tab for the full audit details. Use the Bonuscard search
filters to list finalized, validated, skipped, failed, or not-applicable orders.

Manual Integration Tests
========================

Manual integration tests exist in ``tests/test_bonuscard_integration.py`` and
are designed for local testing only.

Configure ``BONUSCARD_TEST_*`` values in a local ``.env`` file (see
``.env.example``). The non-Bonuscard customer-lock test requires
``BONUSCARD_TEST_CONSUMER`` and ``BONUSCARD_TEST_BONUSCARD_EAN`` (a product on
the Bonuscard API). Optionally set ``BONUSCARD_TEST_NON_BONUSCARD_EAN`` to also
exercise a barcoded product that the Bonuscard API rejects. Catalog probe tests
use the same ``BONUSCARD_TEST_CONSUMER`` as the POS lock test; tests run in a
fixed order and release the customer lock in ``tearDown`` so they do not
interfere with each other. ``test_92_catalog_probe_classifies_known_and_unknown_eans``
asserts that a known Bonuscard EAN is marked **in_catalog** and an unknown EAN
is marked **not_in_catalog** against the live API.

Run only the manual integration suite with::

  --test-tags bonuscard_integration

Use runtime or local secret configuration. Never commit real credentials.

Documentation
=============

Step-by-step cashier and manager guides (English and Swedish) live under
``docs/tutorials/`` in the repository. In Odoo, open
**Bonuscard > Documentation** to open the same guides on GitHub (new browser
tab). When the user language is Swedish, Cashier Guide and Manager Guide open
the Swedish pages (``docs/tutorials/sv/``); otherwise the English pages are
used. The Apps module page also links to them.

Bug Tracker
===========

Bugs are tracked on `GitHub Issues <https://github.com/symbiotech/bonuscard-odoo/issues>`_.

Credits
=======

Authors
-------

* symbiotech
