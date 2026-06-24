# emlx2mbox

Convert an Apple Mail mailbox into a single standard **mbox** file by reading
Mail's on-disk `.emlx` message files directly — bypassing Mail's own
"Export Mailbox" command.

## Why this exists

Apple Mail's **Mailbox → Export Mailbox…** is supposed to produce an mbox file,
but on large or long-lived mailboxes it frequently exports only a fraction of
the messages. A 27 GB mailbox can silently come out as a 3 GB export, with no
error and no indication of what was dropped. Mail rebuilds the export from its
own index, and any message whose index entry is missing, stale, or unreadable
is skipped.

This script ignores Mail's index entirely. It walks the mailbox folder on disk,
reads **every** `.emlx` file it finds, and writes each one into a proper mbox
file. Because it works from the raw message files rather than Mail's index, it
recovers messages that the built-in export leaves behind.

## How Apple Mail stores messages

On disk, an Apple Mail mailbox is **not** an mbox file — it is a directory
ending in `.mbox` that contains one file per message:

```
Archives.mbox/
└── <UUID>/
    └── Data/
        ├── 0/ 1/ 2/ … 9/      (hash-sharded subfolders)
        │   └── …/Messages/
        │       ├── 123456.emlx
        │       ├── 123457.emlx
        │       └── …
        └── …
```

Each `.emlx` file is:

1. A first line containing the byte length of the message.
2. The complete RFC-822 message (headers + body, with any attachments encoded
   inline).
3. A trailing Apple property-list (plist) block of metadata.

The script reads the length, extracts exactly that many bytes (the message),
and discards the plist.

## Requirements

- **Python 2.7 or Python 3** — runs on either, no code changes.
- **No third-party packages.** Standard library only.

This dual compatibility is deliberate: older Macs (e.g. macOS 10.14 Mojave)
ship only Python 2.7, and installing a modern Python 3 there can be awkward.
The script runs as-is on the Python that's already present.

## Usage

```bash
python emlx2mbox.py "/path/to/Mailbox.mbox" output.mbox
```

- The first argument is the on-disk `.mbox` **directory** (the one containing
  the `UUID/Data/...` tree shown above).
- The second argument is the mbox file to create.

The walk is recursive, so any nested sub-mailboxes are merged into the same
output file. To keep sub-mailboxes separate, run the script once per leaf
`.mbox` directory.

### Finding the mailbox on disk

Apple Mail keeps mailboxes under `~/Library/Mail/V*/` (the `V` number depends on
the macOS version). To list your mailboxes by size and find the large one:

```bash
find ~/Library/Mail -type d -name "*.mbox" -exec du -sh {} \; 2>/dev/null | sort -h | tail
```

## Important: Full Disk Access (macOS Mojave and later)

Since macOS 10.14, `~/Library/Mail` is protected by the system privacy
controls. A Terminal without permission will get `Operation not permitted`, and
the script will report `0 messages` because its directory walk is blocked.

Grant access before running:

1. **System Preferences → Security & Privacy → Privacy**.
2. Unlock with the padlock.
3. Select **Full Disk Access**.
4. Add **Terminal** (`/Applications/Utilities/Terminal.app`) and tick it.
5. **Quit Terminal completely and reopen it** — the permission only applies to
   a fresh launch.

Verify access with a quick count, which should be non-zero:

```bash
find "/path/to/Mailbox.mbox" -name "*.emlx" | wc -l
```

## Output format

The script writes **mboxrd**-style mbox:

- Each message is preceded by a synthesized `From ` separator line, built from
  the message's `From:` address and `Date:` header (falling back to sensible
  defaults when those are missing or unparseable).
- Any body line beginning with `From ` (or `>From `, `>>From `, …) gets an
  extra `>` prepended, so message boundaries can't be misread on import.

This format imports cleanly into Thunderbird, mutt, and other mbox-aware tools.

## Progress reporting

When run in an interactive terminal, the script shows a live progress bar with
percentage, message count, GB processed, and an ETA. Progress is measured by
bytes rather than message count, since message sizes vary widely (a message with
a large attachment can be thousands of times bigger than a plain-text one).

When output is redirected to a file or pipe, the bar is suppressed and only the
final summary is printed.

## Attachments and a note on file size

For normally downloaded messages, each `.emlx` already contains its attachments
inline. The script therefore produces a complete mbox with attachments included.

Two things to be aware of:

- **The mbox may be smaller than the mailbox folder on disk.** Apple Mail keeps
  separate *decoded* copies of attachments (for Quick Look) alongside the
  `.emlx` files. Those copies inflate the folder's total size but are duplicates
  of data already inside the messages, so they are not written to the mbox.

- **`.emlxpart` files.** In some partial-download scenarios, Mail stores certain
  MIME parts separately as `.emlxpart` files instead of inside the `.emlx`. The
  script detects these and prints a warning with their total size if any are
  found. If that size is significant, those attachments are **not** in the
  output and would require MIME reassembly to recover. Most mailboxes have no
  `.emlxpart` files at all.

## Verifying the result

```bash
ls -lh output.mbox
grep -c '^From ' output.mbox
```

The `^From ` count should closely match the `wrote N messages` figure the script
prints. (mboxrd quoting prevents stray body lines from inflating the count.)

## Importing into a mail client

The simplest path is **Thunderbird** with the **ImportExportTools NG** add-on:

> Tools → ImportExportTools NG → Import mbox file → choose `output.mbox`

## Limitations

- Does not reassemble `.emlxpart` MIME parts (it warns when they're present).
- The synthesized `From ` separator uses the parsed sender/date; it is a valid
  mbox envelope line, not a reconstruction of the original SMTP envelope.

## License

MIT. See `LICENSE`.
