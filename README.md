# env-doctor

Reports drift between `.env.example` and a real `.env` (or the process environment): keys that are
missing and keys that are undocumented. It compares key names only and never prints values or any
text from `.env` (see [Output](#output)). Built for pre-commit hooks and CI. No runtime
dependencies.

## Install

Python 3.13+ and [uv](https://docs.astral.sh/uv/). Run it from a clone. It is not published to
PyPI, and a package of this name there is not this one.

```bash
git clone https://github.com/secopdotdev/env-doctor-public
cd env-doctor-public
uv sync
uv run env-doctor --help
uv tool install .        # puts `env-doctor` on your PATH, as used below
```

## Usage

```bash
env-doctor                                  # .env.example against .env
env-doctor .env.example .env.staging        # other files
env-doctor --target-env                     # against the process environment
env-doctor --strict                         # undocumented keys fail too
env-doctor --format json
```

| Exit code | Meaning |
|---|---|
| 0 | No missing keys (and, with `--strict`, no extra keys) |
| 1 | Drift found |
| 2 | The check could not run (file missing, unreadable or not UTF-8, a quoted value that is never closed, text other than a comment after a closing quote, an unquoted PEM block, a line in `.env.example` that cannot be parsed or whose value starts with `=`, bad arguments, internal failure) |

## Output

In a malformed file, part of a value can look like a key name. For example, when a value is split
over several lines without quotes, a continuation line that ends in `=` (common with base64) is
read as a key. So nothing read from `.env` is printed:

- An undocumented (EXTRA) key is given by its line number in `.env`, never by name.
- A repeated key is given by line number and file name.
- A missing (MISSING) key is named from `.env.example`, if the name looks like `[A-Z_][A-Z0-9_]*`.
  Any other is given by its line number in `.env.example`.

```text
MISSING       DATABASE_URL
MISSING       line 4
EXTRA         line 7
```

With `--format json`, a finding without a printable name has `"key": null` and a `"line"` number.

`.env.example` is treated as a committed template that holds no secrets: its conventional names are
printed. Do not pass a real env file as the first argument, which is the example file.

## pre-commit hook

```yaml
repos:
  - repo: https://github.com/secopdotdev/env-doctor-public
    rev: <commit SHA>
    hooks:
      - id: env-doctor
```

## Development

```bash
uv run pytest
uv run ruff check .
uv run pyright
```

The `.env` files under `tests/fixtures/` hold placeholder values on purpose.

## License

[MIT](LICENSE)
