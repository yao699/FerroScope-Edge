"""Tiny command-line parser shared by the K230 scripts (no argparse dependency).

Supported forms:
    --count 30            --count=30
    --to-ide              (boolean flag, default False)
    --no-display          (negates a boolean default True)
"""


def _coerce(text, default):
    if isinstance(default, bool):
        value = text.lower()
        if value in ("1", "true", "yes", "on"):
            return True
        if value in ("0", "false", "no", "off"):
            return False
        raise ValueError("expected a boolean, got %r" % text)
    if isinstance(default, int) and not isinstance(default, bool):
        return int(text)
    if isinstance(default, float):
        return float(text)
    if default is None:
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            pass
        return text
    return text


def usage(defaults):
    lines = ["options (defaults in brackets):"]
    for key in sorted(defaults):
        flag = "--" + key.replace("_", "-")
        lines.append("  %-24s [%r]" % (flag, defaults[key]))
    lines.append("  --no-display / --no-overlay negate the corresponding boolean")
    return "\n".join(lines)


def parse_opts(argv, defaults):
    opts = {}
    for key in defaults:
        opts[key] = defaults[key]

    i = 0
    while i < len(argv):
        arg = argv[i]
        if not arg.startswith("--"):
            raise ValueError("unexpected positional argument: %r" % arg)
        token = arg[2:]

        if token == "help":
            print(usage(defaults))
            raise SystemExit(0)

        if "=" in token:
            token, text = token.split("=", 1)
            key = token.replace("-", "_")
            if key not in opts:
                raise ValueError("unknown option: --%s" % token)
            opts[key] = _coerce(text, opts[key])
            i += 1
            continue

        key = token.replace("-", "_")
        if key.startswith("no_") and key[3:] in opts and isinstance(opts[key[3:]], bool):
            opts[key[3:]] = False
            i += 1
            continue

        if key not in opts:
            raise ValueError("unknown option: --%s" % token)

        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            opts[key] = _coerce(argv[i + 1], opts[key])
            i += 2
        elif isinstance(opts[key], bool):
            opts[key] = True
            i += 1
        else:
            raise ValueError("option --%s needs a value" % token)

    return opts