#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Convert an Apple Mail .mbox *folder* (a directory of .emlx files) into a
single real mbox file, bypassing Mail's own exporter.

Runs on both Python 2.7 and Python 3.

Usage:
    python emlx2mbox.py "/path/to/Folder.mbox" output.mbox

Point the first argument at the on-disk *.mbox directory* (the one that
contains a UUID/Data/.../Messages/*.emlx tree). The script walks it
recursively, so nested sub-mailboxes are included too.
"""

from __future__ import print_function, division

import sys
import os
import re
import time
from email.utils import parsedate_tz, mktime_tz

try:
    from email import message_from_bytes as _parse_msg
except ImportError:  # Python 2.7
    from email import message_from_string as _parse_msg

# mboxrd quoting: any line that is >*From  gets one more '>'.
FROM_RE = re.compile(br'^(>*From )', re.MULTILINE)


def read_emlx(path):
    """Return the raw RFC-822 message bytes from an .emlx file.

    An .emlx file is: a first line holding the message byte count, then the
    message itself, then a trailing Apple metadata plist that we discard.
    """
    f = open(path, 'rb')
    try:
        first = f.readline()
        try:
            length = int(first.strip())
            return f.read(length)
        except ValueError:
            # No valid length line: fall back to stripping the trailing plist.
            f.seek(0)
            data = f.read()
            idx = data.rfind(b'\n<?xml')
            return data if idx == -1 else data[:idx]
    finally:
        f.close()


def make_from_line(raw):
    """Synthesize a valid mbox 'From ' separator line for one message."""
    sender = 'MAILER-DAEMON'
    tt = None
    try:
        msg = _parse_msg(raw)
        fhdr = msg.get('From')
        if fhdr:
            m = re.search(r'[\w.\-+]+@[\w.\-]+', fhdr)
            if m:
                sender = m.group(0)
        dhdr = msg.get('Date')
        if dhdr:
            parsed = parsedate_tz(dhdr)
            if parsed:
                tt = time.gmtime(mktime_tz(parsed))
    except Exception:
        pass
    if tt is None:
        tt = time.gmtime()
    ts = time.strftime('%a %b %d %H:%M:%S %Y', tt)
    line = 'From {0} {1}\n'.format(sender, ts)
    if not isinstance(line, bytes):
        line = line.encode('utf-8', 'replace')
    return line


def main():
    if len(sys.argv) != 3:
        print('usage: emlx2mbox.py <source .mbox folder> <output.mbox>',
              file=sys.stderr)
        sys.exit(2)

    src, out = sys.argv[1], sys.argv[2]

    paths = []
    total_bytes = 0
    emlxpart = 0
    emlxpart_bytes = 0
    for root, _dirs, files in os.walk(src):
        for name in files:
            if name.endswith('.emlx'):
                full = os.path.join(root, name)
                paths.append(full)
                try:
                    total_bytes += os.path.getsize(full)
                except OSError:
                    pass
            elif name.endswith('.emlxpart'):
                emlxpart += 1
                try:
                    emlxpart_bytes += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
    paths.sort()

    total = len(paths)
    written = 0
    skipped = 0
    done_bytes = 0
    start = time.time()
    last_draw = [0.0]
    bar_active = sys.stderr.isatty()

    def draw(force=False):
        now = time.time()
        if not force and now - last_draw[0] < 0.2:
            return
        last_draw[0] = now
        processed = written + skipped
        if total_bytes:
            frac = done_bytes / total_bytes
        elif total:
            frac = processed / total
        else:
            frac = 1.0
        if frac > 1.0:
            frac = 1.0
        elapsed = now - start
        eta = (elapsed / frac - elapsed) if frac > 0 else 0
        width = 30
        filled = int(width * frac)
        bar = '#' * filled + '-' * (width - filled)
        sys.stderr.write(
            '\r[{0}] {1:5.1f}%  {2}/{3} msgs  '
            '{4:.2f}/{5:.2f} GB  ETA {6}m{7:02d}s '.format(
                bar, frac * 100, processed, total,
                done_bytes / 1e9, total_bytes / 1e9,
                int(eta) // 60, int(eta) % 60))
        sys.stderr.flush()

    o = open(out, 'wb')
    try:
        for p in paths:
            try:
                sz = os.path.getsize(p)
            except OSError:
                sz = 0
            try:
                raw = read_emlx(p)
            except Exception as e:
                if bar_active:
                    sys.stderr.write('\r\033[K')
                print('skip {0}: {1}'.format(p, e), file=sys.stderr)
                skipped += 1
                done_bytes += sz
                if bar_active:
                    draw(force=True)
                continue
            if not raw:
                skipped += 1
                done_bytes += sz
                if bar_active:
                    draw()
                continue
            o.write(make_from_line(raw))
            body = FROM_RE.sub(br'>\1', raw)
            o.write(body)
            if not body.endswith(b'\n'):
                o.write(b'\n')
            o.write(b'\n')
            written += 1
            done_bytes += sz
            if bar_active:
                draw()
    finally:
        o.close()

    if bar_active:
        draw(force=True)
        sys.stderr.write('\n')

    print('wrote {0} messages to {1} ({2} skipped)'.format(
        written, out, skipped), file=sys.stderr)
    if emlxpart:
        print('NOTE: found {0} .emlxpart files ({1:.2f} GB). These are '
              'separately-stored MIME parts (attachments) NOT contained in '
              'the .emlx files. If that size is significant, the mbox is '
              'missing those attachments and the parts need reassembly.'.format(
                  emlxpart, emlxpart_bytes / 1e9), file=sys.stderr)


if __name__ == '__main__':
    main()
