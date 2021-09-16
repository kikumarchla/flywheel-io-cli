PLATFORM ?= linux
SHELL    := bash
SHELLOPT := -euo pipefail
XZ_OPT   := -9eT 0

PYTHON_VERSION   := $(shell cat PYTHON_VERSION)
PYTHON_MINOR     := $(shell PYTHON_VERSION=$(PYTHON_VERSION); echo $${PYTHON_VERSION%.*})
PYTHON_BUILD_DIR := build/python-$(PLATFORM)
PYTHON_ARCHIVE   := dist/python-$(PYTHON_VERSION)-$(PLATFORM)-x86_64.tar.xz

ifdef CI_COMMIT_TAG
CLI_FULLVER := $(CI_COMMIT_TAG)
CLI_VERSION := $(CI_COMMIT_TAG)
else
VERSION := $(shell grep "^version" pyproject.toml | sed -E 's/.*"(.*)"/\1/')
BRANCH := $(or $(CI_COMMIT_REF_NAME),$(shell git rev-parse --abbrev-ref HEAD))
BRANCH := $(shell echo $(BRANCH) | tr '[:upper:]' '[:lower:]' | tr - .)
COMMIT := $(or $(CI_COMMIT_SHORT_SHA),$(shell git rev-parse --short=8 HEAD))
# TODO consider disabling merged result pipelines for meaningful commit hashes
# TODO latest stable vs latest development (see also: install.sh)
CLI_FULLVER := $(VERSION)+$(BRANCH).$(COMMIT)
CLI_VERSION := $(subst master,latest,$(BRANCH))
endif
CLI_BUILD_DIR    := build/cli-$(PLATFORM)
CLI_BUILD_SUBDIR := $(CLI_BUILD_DIR)/lib/python$(PYTHON_MINOR)/site-packages
CLI_WHEEL        := dist/fw_cli-$(CLI_FULLVER)-py3-none-any.whl
CLI_ARCHIVE      := dist/fw-cli-$(CLI_VERSION)-$(PLATFORM)-x86_64.tar.xz
PIP_INSTALL_ARGS := --no-deps --no-compile --upgrade --target $(CLI_BUILD_SUBDIR)

ifeq ($(PLATFORM),linux)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION)-x86_64-unknown-linux-gnu-pgo%2Blto
PLATFORM_WHEEL  := manylinux2014_x86_64
else ifeq ($(PLATFORM),darwin)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION)-x86_64-apple-darwin-pgo%2Blto
PLATFORM_WHEEL  := macosx_10_10_x86_64
endif

dist: linux darwin  ## Create CLI and python dist/ archives for linux and darwin
	# TODO consider install.sh versioning
	cp install.sh dist
	cd dist; \
	for FILE in `find . -type f | sed -E 's|^./||' | sort`;  do \
		echo $$FILE | grep -Eqx 'install\.sh|.*\.tar\.xz' || continue; \
		shasum -a256 $$FILE >$$FILE.sha256; \
	done
install: dist  ## Extract dist/ archives to the install/ directory
	rm -rf install && mkdir -p install
	cp -r dist install
	FW_CLI_INSTALL_DIR=$$(pwd)/install ./install.sh $(CLI_VERSION)
	./install/fw --version
linux darwin:
	PLATFORM=$@ make cli python
cli: $(CLI_ARCHIVE)  ## Create CLI archive for PLATFORM [default: linux]
python: $(PYTHON_ARCHIVE)  ## Create python archive for PLATFORM [default: linux]
clean:  ## Remove the build/, dist/ and install/ directories
	rm -rf build dist install
help:  ## Show this help and exit
	@printf "Usage: make TARGET\n\n"
	@grep "##" Makefile | grep -v Makefile | sed -E "s/(.*):.*## (.*)/\1\t\2/"
.PHONY: dist linux darwin cli python install clean help

$(CLI_ARCHIVE): $(CLI_WHEEL)
	mkdir -p $(CLI_BUILD_SUBDIR)
	poetry export --without-hashes | sed 's/;.*//' >$(CLI_BUILD_DIR)/requirements.txt
	poetry run pip install $(PIP_INSTALL_ARGS) $(CLI_WHEEL)
	poetry run pip install $(PIP_INSTALL_ARGS) \
		--platform $(PLATFORM_WHEEL) --requirement $(CLI_BUILD_DIR)/requirements.txt
	cd $(CLI_BUILD_SUBDIR); \
		find . -type d \( -name test -o -name tests -o -name __pycache__ \) | xargs rm -rf; \
		poetry run python -m compileall -bqj0 . || :; \
		find . -type f -name '*.py' -delete
	cp PYTHON_VERSION $(CLI_BUILD_DIR)/PYTHON_VERSION
	tar cJf $(CLI_ARCHIVE) --sort=name -C $(CLI_BUILD_DIR) .

$(CLI_WHEEL):
	sed -Ei.bkp "s/^version.*/version = \"$(CLI_FULLVER)\"/" pyproject.toml
	poetry build --format wheel
	mv pyproject.toml.bkp pyproject.toml

$(PYTHON_ARCHIVE):
	rm -rf $(PYTHON_BUILD_DIR) && mkdir -p $(PYTHON_BUILD_DIR)
	curl -fLSs https://api.github.com/repos/indygreg/python-build-standalone/releases \
		| jq -r ".[].assets[].browser_download_url" | grep $(PLATFORM_PYTHON) | head -n1 \
		>$(PYTHON_BUILD_DIR)/python-build-standalone
	curl -fLSs `cat $(PYTHON_BUILD_DIR)/python-build-standalone` \
		| tar xI zstd -C $(PYTHON_BUILD_DIR)
	cd $(PYTHON_BUILD_DIR)/python/install/lib; \
		find . -type d \( -name test -o -name tests -o -name __pycache__ \) | xargs rm -rf; \
		poetry run python -m compileall -bqj0 . || :; \
		find . -type f -name '*.py' -delete
	rm -rf $(PYTHON_BUILD_DIR)/python/install/share
	tar cJf $(PYTHON_ARCHIVE) --sort=name -C $(PYTHON_BUILD_DIR)/python/install .
