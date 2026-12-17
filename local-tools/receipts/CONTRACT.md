# Receipts: contract

Each message that we send or receive gets a receipt. The receipt names the promises and asks in the message, or it says "none" and gives a reason. Code decides what must be read. A model reads. A person, or a register row, closes.

**Files.** `receipts` (code), `selftest.py` (run with `--selftest`), `receipts.example.json` (neutral example). The real config is `~/.claude/bin/receipts.json`, outside git, because it names client paths. The store folder holds `receipts.jsonl` (append only), `receipts-baseline.json`, `receipts-seen.json`, `receipts-proposed.tsv` and `receipts.lock`.

**Exit codes.** 0 = all is in order. 1 = something is listed or refused. 2 = could not run.

## Inventory
- **R-01** Each line that is not blank, in each configured file, is in exactly one message. `split` is `file` (one mail), `section` (one heading) or `entry` (one bullet or table row).
- **R-02** A message has a stable id and a content hash. A line added in the middle of a file does not void the other receipts.
- **R-03** A changed message voids its receipt. The state is CHANGED.
- **R-04** A message is owed a reading if its date is on or after `start_date`, if it has no date, or if it is not in the baseline with the same hash. The latest date in the path, the heading or the start of the entry is the date.
- **R-05** `inventory --baseline` runs one time. A second run is refused (exit 2).
- **R-06** A configured source with no file, an empty file, or a file that does not read gives exit 2 for each command.

## Reading
- **R-07** One model call reads one message, with no tools, no settings and an empty work folder. Thus a message cannot change the receipt of a different message.
- **R-08** A reply is one JSON object with the exact keys. Each other reply is refused, and the message stays unread.
- **R-09** Each quote is word for word in the message (spaces and quote marks are made equal first). One false quote refuses the full reply.
- **R-10** "None" has a reason from this list: kept, quoted_old, courtesy, hypothetical, third_party, information_only. "Kept" and "quoted_old" also need words from the message.
- **R-11** A second reader with a different prompt reads each "none" on a message with a question mark, a future word or a date. It also reads a sample of all messages (`sample_pct`, default 10). Without it, the state is UNCHECKED and the message is not complete.
- **R-12** If the second reader finds more, its items go into the receipt and `check` shows DISAGREE. The second reader cannot remove an item. A second reading of the same item (same side, same sort, one quote inside the other) is not a new item.
- **R-13** If the reader gives no reply, or no message in the run gets a valid reading, the exit code is 2. `read` stops at `--max-usd`. Receipts that are already written stay.
- **R-14** `read --dry-run` makes no call and writes nothing.

## Closing
- **R-15** An item is resolved if the register has a row with its id in `id`, `covers` or `source_ids`, if `resolve --register` names a real row, or if `resolve --disposition` has a proof.
- **R-16** A proof is `path::words`. The file is under the root, and the words are in it. `check` opens the proof again each time.
- **R-17** For "kept", the words are not the promise itself, and the file has a date in its path that is not older than the message.
- **R-18** `check` gives 0 only if each owed message has a valid receipt and each item is resolved. Open items of a message that is no longer there are listed as GONE.
- **R-19** `check` shows NEW lines first, then our items, with 25 lines at most and the counts last. Only a printed line becomes "seen".
- **R-20** No command writes to the register. `receipts-proposed.tsv` is made again after each write, with one row of 14 columns for each open item. To accept a row, copy it into the register.
- **R-21** A damaged store line gives exit 2. A receipt that a person edits must pass R-08 and R-09 again.
- **R-22** `record ID --by NAME` takes a person's reading through the same rules, R-11 included.

## Changes to the design, with reasons
1. **Baseline (R-04).** Old ledgers continue to grow. A date rule alone does not see a new line with no date.
2. **`record` and `resolve`.** Without them, a refused message or a closed item could never go green.
3. **Resolutions are separate lines in the store.** An append-only file cannot change a receipt.

## Known limits
- Sections that start with the same eight words share an id base. A new section above them makes the others UNREAD, and they are read again.
- The tool reads files, not mailboxes. A sent mail with no file in the record has no message here.
- If both readers miss an item, no code finds it.
- A proof shows that words exist. It does not show that they answer the promise.
