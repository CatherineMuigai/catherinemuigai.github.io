# Batch Desk

**Check the batch before it goes in.** A browser-only portfolio prototype for reviewing an outlet-onboarding export before importing it into a new system. It was inspired by real data migration work; the specification, example, data and exports are fictional. No employer system is connected.

## Try it in 60 seconds

1. Open the live demo, or save and open the supplied index.html offline.
2. Click **Load sample (12 records)**. The reconciliation should read **12 checked = 5 ready + 7 held**. Use **Filter by issue → Duplicate key** to see the two submissions with the same Kenya key.
3. Download the clean CSV and the review CSV. The clean file only has rows that pass these checks. The review file lists a source record number, the field, an issue code and the next action; it does not reproduce raw cell contents. One record can create several issue entries.
4. Download the template to test your own fictional or anonymised batch. Nothing is uploaded or retained by the page. Treat the clean download as containing source data. Keep the original and correct it separately.

## What the rules do

- Read a comma-separated UTF-8 file, including quoted commas, newlines and doubled quotes, up to 1 MB and 10,000 data records. Missing or repeated headers or invalid quoting block the batch; a wrong number of fields holds the affected row. Blank records are reported separately.
- Require `record_id`, `business_name` and `country`; accept an optional `email` column. Drop other columns from both downloads. The app checks format, not whether an address exists or a business is registered.
- Standardise the country and trim names. Scope repeat keys to country plus normalised ID. Hold all copies of a duplicate key instead of guessing which is correct.
- Use neutral descriptions for review items and hold business names with obvious spreadsheet formula prefixes. This is a limited CSV control, not certification of arbitrary untrusted files.
- Reconcile input data records against ready and held counts. Filter the review screen without changing either export. This does not push data into another system.

## How to explain it in an interview

Start with the business risk: two people load the same business into a new platform, an incomplete record slips through, or a cleanup step deletes entries nobody can trace. Then show the 12-row sample. Filter to the two repeated KE records. Point out that the same ID in KE and TZ isn't a duplicate under the stated rule. Explain why a held record is a review decision, not deleted data. Discuss what you would verify with the data owner before using real files: the schema, duplicate rule, allowed countries, and permission to handle the data.

## Build and tests

The HTML works without dependencies. Node is needed only to rebuild and run tests.

1. Run `node --test source/test.cjs` from this folder. The 11 tests cover parsing, rules, and exports.
2. Run `node build.cjs`; open `index.html`. Source code is split into the parser/rules and the display/download interface.
3. For any change to a rule, add one row that should pass and one that should be held. Check the totals and which records enter each export.

