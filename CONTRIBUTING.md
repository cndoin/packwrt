# Contributing

Thanks for helping. This project is a skill for AI coding agents, so the bar for
clarity is higher than for normal code: every instruction you add will be read
literally by a model that cannot ask follow-up questions mid-task.

## Ground rules

1. **Standard library only.** No third-party Python dependencies, ever. The suite
   must run on a bare `python3` on Windows, macOS and Linux with no network.
2. **Pure ASCII in templates and scripts.** `assets/templates/` is copied verbatim
   into generated packages. A non-ASCII byte in a Makefile or shell script breaks
   builds on hosts with a non-UTF-8 locale. Prose in `references/`, `README*` and
   `CHANGELOG.md` may of course be any language.
3. **LF line endings everywhere.** CRLF in a generated `Makefile` produces
   `missing separator`; CRLF in a generated shell script produces a confusing
   `not found` on the device. `.gitattributes` enforces this — do not disable it.
4. **TABs for recipe lines.** If you touch a `Makefile` or a `*.tmpl` containing
   one, verify with `cat -A` or the validator. Spaces here are the single most
   common cause of a failed build.
5. **Do not duplicate content between `SKILL.md` and `references/`.** `SKILL.md`
   stays lean (it is loaded on every trigger); detail goes into `references/`.

## Development loop

```sh
make test          # 44 checks: all package types, invariants, ipk/apk parsing
make check         # byte-compile every script
make env           # which OpenWrt build route can this machine use?
make scaffold      # generate one of every type into build/demo-feed
```

Direct equivalents if you have no `make`:

```sh
python -m unittest discover -s tests -v
python -m py_compile scripts/*.py tests/*.py
```

No Docker or OpenWrt toolchain is needed for any of the above. CI additionally
builds the suite on Ubuntu, macOS and Windows, so a change that only works on
your platform will be caught.

## Adding a package type

1. Add the templates to `assets/templates/`. Name them `<what>.tmpl` and use
   `@@NAME@@` style placeholders (not `{{ }}` — that collides with GitHub
   Actions expressions).
2. Register the destination→template mapping in `plan_for()` in
   `scripts/scaffold_package.py`.
3. Add a matching functional test body to `TEST_BODIES` so the generated
   `test.sh` actually exercises the package.
4. Extend `PKG_TYPES`, the `unique` name map in `tests/test_skill.py`, and the
   loop in `.github/workflows/ci.yml`.
5. Document it in `SKILL.md` (the type table) and both READMEs.

## Adding a validation rule

Rules live in `scripts/validate_package.py`. Two requirements:

- **No false positives on the generated scaffolding.** `make test` fails if a
  freshly scaffolded feed is not clean, so verify against all six types.
- **Add a negative test** to `tests/test_skill.py` proving the rule fires on
  deliberately broken input. A rule without a negative test rots silently.

Prefer `WARN` unless the package genuinely will not build or will not work.
Over-eager `ERROR`s train people to ignore the validator.

## Adding reference material

Put it in the right existing file rather than creating a new one:

| Topic | File |
| --- | --- |
| Makefile variables, macros, install patterns | `references/makefile-reference.md` |
| LuCI apps, JS views, menu/ACL, rpcd | `references/luci-app-guide.md` |
| Build routes, ipk/apk, install, testing | `references/build-and-test.md` |
| Licences, SPDX, compliance | `references/licensing.md` |
| Symptom → cause → fix | `references/troubleshooting.md` |

Every entry in `troubleshooting.md` must be a failure you actually hit or
verified from upstream sources. Speculative entries make the file untrustworthy.

## Upstream accuracy

Version-sensitive facts (the opkg→apk switch, SDK image tags, `luci.mk` variables,
package-manager flags) must be checked against upstream before being changed —
`openwrt.org/docs`, `git.openwrt.org`, and the `openwrt/openwrt` tree. Say where a
fact came from if it is not obvious.

## Commits and PRs

- Prefix the subject with the area: `scaffold:`, `validate:`, `inspect:`,
  `templates:`, `references:`, `ci:`, `docs:`.
- One logical change per commit.
- Fill in the PR template checklist.
- `make test` must pass. If you are changing a template, confirm the generated
  output too — the suite checks the invariants, not your intent.

## Licence

By contributing you agree that your work is licensed under the MIT licence in
`LICENSE`.
