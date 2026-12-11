---
name: read-invoice
description: How to read one Northleaf invoice file and record its five fields with a source line for each. Use when you are asked to read or record an invoice from invoices/incoming.
---

# Read one invoice

1. Open the file with Read. Read the whole file before you write anything, because the layouts vary.
2. Find the five fields: `vendor_name`, `invoice_number`, `po_reference`, `invoice_date` and `total`.
3. Open the invoice in the shared record with the invoice_open tool, using the file's path.
4. For each field you can read, call field_write with the field name, the value, the source file and the line number where you found it.
5. Keep the invoice ID and the vendor invoice number apart. Only the vendor invoice number goes in invoice_number.
6. Write money as a plain number with two decimals, in US dollars, for example 3228.61.

## Layouts you will see

- **Labelled block.** Lines such as `Vendor: ...`, `Invoice number: ...`, `PO reference: ...` and `Total due: ...`.
- **Letter in prose.** The vendor name is on a `From:` line, the invoice number and date are in a sentence, and the total is in a sentence such as "The total due is USD ...". Some letters say they have no PO. Then leave po_reference out and say so.
- Some files are messy. A value may appear twice, or with a different label. If two values disagree, leave the field out and say which two you saw.

- **Table layout.** A title line such as `Dunmore Components  -  TAX INVOICE`, then a header row `Inv No | Date | PO`, then one row with the invoice number, date and PO separated by `|`. Line items follow under `Description | Amount (USD)`. The total is on a row such as `TOTAL DUE | USD 56715.90`. The vendor is the title line. Use the row under `Inv No | Date | PO` for invoice_number, invoice_date and po_reference. Use the `TOTAL DUE` row for total.
- **European number format.** Some amounts use a comma for the decimal point and a dot for thousands, such as `1.234,22`. Read it as 1234.22, so it is written as 1234.22. Check that the line items add up to the subtotal before you write it. If they do not, leave total out and say so.

## When something is unclear

- If a field is missing, do not guess it. Leave it out and say so.
- If the layout matches neither example, read the file again. If it still does not match, stop and report what you saw.

## What to send back

The invoice ID, the number of fields recorded out of five, and the names of any fields left out, each with a short reason.
