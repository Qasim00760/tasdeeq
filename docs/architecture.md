# Architecture and invariants

The browser communicates only with the API. The Vite proxy forwards /api in development. Vercel builds the production frontend with a public API origin. Brand text lives in src/api.ts.

## Request boundary

Supabase verifies a password. The server returns an opaque random session and persists only its hash. A membership lookup on every request supplies the actor, role and organization. Organization selection at login must come from the actor's own membership list. Demo keys select a temporary organization only. Business queries bind organization IDs from this context. The file path is composed of two UUIDs, never a supplied filename.

## Reading a document

1. Validate content, limits and encryption. Store private bytes and write a document, invoice and job. Database rollback covers the three rows together. Object storage cannot join that transaction. A process failure after writing bytes can leave an orphan.
2. Claim a due job with FOR UPDATE SKIP LOCKED, generate a lease and commit. The invoice ID is also the document ID. Retries reuse it. The three-minute lease allows recovery if the worker exits. A slow call may be billed twice after a lease expires. Only the current lease may commit results.
3. Read through the configured provider. The model has no tools. Validate a closed Pydantic schema. Preserve raw fields and original lines. Normalize amounts and dates, then verify source substrings against their stated PDF pages. Only one unambiguous PDF text hit supplies a highlight. A scan is marked unchecked; unverified key financial fields require manual review. A literal match whose normalized amount or identifier disagrees with the model value also requires review. QR extraction runs on rendered pages.
4. Compare deterministic rules, write individual results and route unresolved blocks to review. The UI polls queue state and shows reading or checking while observed. Quick operations can finish between polls. The supported actions are retry, resubmit via correction, override with reason, approve, reject and export.

## Ordering and concurrency

A locked organization row serializes check updates and final approval within that organization. A version supplied by the browser must match the current invoice version. An edit clears prior votes, overrides and approval time before recomputation. The link table records the PO SKU even when a description was used to match. Only approved and exported invoices consume PO quantities. All matching rows of the current invoice are summed before comparison. Price and quantity tolerances are absolute. The same numeric approval threshold is evaluated independently in each invoice currency.

Exact duplicate checks use the hash or normalized supplier and invoice number regardless of amount or currency. Line arithmetic discrepancies block readiness. Similarity warnings use a seven-day window and a 0.75 sequence ratio. Supplier records are matched by normalized name. Suggested POs are ranked using item overlap and amount and require confirmation. The quantity difference is ordered minus previously approved minus the current invoice. Negative purchase-order quantities require manual review.

## Exports and evidence

A unique organization, format and canonical ID set yields the stored bytes on repeated requests. CSV contains invoice headers. JSON includes rows and comparisons. Excel has three typed sheets. A webhook export commits an immutable batch and queues delivery. Exported means that the batch was created. History separately records delivery attempts. The receiver must deduplicate by Idempotency-Key. History rejects direct updates, deletes and truncation. Expiration removes a complete demo tenant by cascading the organization deletion.

## Operational boundaries

This is a single-region small-team design. Full supplier and PO matching scans and organization-wide locks trade throughput for simple consistency. Use separate worker processes for isolation. The combined supervisor runs API and worker on a single free web instance. A sleeping host pauses the worker and cleanup. Figure calculations read Postgres, group approved totals by currency and exclude prepared examples from processing-time averages. The latest Quality report is a static artifact produced outside the request path.
