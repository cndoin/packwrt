# Maintainer helpers for PackWrt.
#
# The skill itself has no build step - these targets are for developing and
# testing the tooling. Everything runs on Windows, macOS and Linux, and needs
# nothing but Python 3.8+ (no Docker, no network).

PYTHON ?= python3
SKILL_NAME := packwrt
DEMO_MAINT := "Demo Maintainer <demo@example.com>"

.PHONY: help test check env scaffold install package clean

help:
	@echo "make test      - run the self-test suite (no Docker, no network)"
	@echo "make check     - byte-compile every script and test"
	@echo "make env       - report which OpenWrt build route this machine can use"
	@echo "make scaffold  - generate one of every package type into build/demo-feed"
	@echo "make install   - copy this skill into ~/.workbuddy/skills/"
	@echo "make package   - write dist/$(SKILL_NAME).zip"
	@echo "make clean     - remove build/ and dist/ and __pycache__"

test:
	$(PYTHON) -m unittest discover -s tests -v

check:
	$(PYTHON) -m py_compile scripts/scaffold_package.py scripts/validate_package.py \
		scripts/inspect_artifact.py scripts/check_env.py scripts/fix_exec_bits.py \
		tests/test_skill.py
	@echo "OK: all scripts compile"

env:
	$(PYTHON) scripts/check_env.py

scaffold:
	$(PYTHON) scripts/scaffold_package.py --type luci-app --name luci-app-demo \
		--title "Demo" --version 1.0.0 --license GPL-2.0-only \
		--maintainer $(DEMO_MAINT) --out build/demo-feed
	$(PYTHON) scripts/scaffold_package.py --type c-daemon --name demo-agent \
		--title "Demo agent" --version 1.0.0 --license GPL-2.0-only \
		--maintainer $(DEMO_MAINT) --out build/demo-feed
	$(PYTHON) scripts/validate_package.py build/demo-feed

install:
	$(PYTHON) -c "import shutil,pathlib; d=pathlib.Path.home()/'.workbuddy'/'skills'/'$(SKILL_NAME)'; shutil.rmtree(d, ignore_errors=True); shutil.copytree('.', d, ignore=shutil.ignore_patterns('__pycache__','.git','dist','build','bin','dl','staging_dir'))"
	@echo "installed to ~/.workbuddy/skills/$(SKILL_NAME)"

package:
	$(PYTHON) -c "import pathlib,zipfile; skip={'.git','__pycache__','dist','build','bin','dl','staging_dir'}; out=pathlib.Path('dist'); out.mkdir(exist_ok=True); zf=out/'$(SKILL_NAME).zip'; z=zipfile.ZipFile(zf,'w',zipfile.ZIP_DEFLATED); [z.write(p, pathlib.Path('$(SKILL_NAME)')/p.relative_to('.')) for p in sorted(pathlib.Path('.').rglob('*')) if p.is_file() and not any(s in p.parts for s in skip)]; z.close(); print('wrote', zf)"
	@echo "wrote dist/$(SKILL_NAME).zip"

clean:
	$(PYTHON) -c "import shutil,pathlib; [shutil.rmtree(p, ignore_errors=True) for p in [*pathlib.Path('.').rglob('__pycache__'), pathlib.Path('build'), pathlib.Path('dist')]]"
	@echo "cleaned build/, dist/ and __pycache__"
