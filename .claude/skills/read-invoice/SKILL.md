---
name: read-invoice
description: How to read one Northleaf invoice document into the shared record. Use it whenever a file in invoices/incoming must be recorded.
---

# Read an invoice

1. Open the record entry with invoice_open, giving the document's path, such as invoices/incoming/incoming_01.txt.
2. Find the five fields: vendor_name, invoice_number, po_reference, invoice_date and total.
3. Write each one with field_write, with the file and the line number it came from. The first line of a file is line 1.
4. Write the date as YYYY-MM-DD, such as 2026-05-25.
5. Write the total as digits, a dot and two decimals, such as 1234.50. Take the total due, not the subtotal.

## The three layouts

- Labelled lines: "Vendor:", "Invoice number:", "Invoice date:", "PO reference:", "Total due:".
- A table: the vendor is in the first line, number, date and PO are on the row under "Inv No | Date | PO", and the total is on the "TOTAL DUE" line.
- A letter: the vendor is on the "From:" line, number and date are in the "Please find our invoice" sentence, the PO is in the "purchase order reference" sentence, and the total is in "The total due is".

## When something is unclear

- Some documents write money the European way, such as 1.234,22. That means 1234.22.
- If a document says it has no purchase order, write po_reference as empty and point at the line that says so.
- If any other field cannot be read, leave it out and say so. Never guess.

## What to send back

The invoice ID, each field with its value and line, and the fields that could not be read.
