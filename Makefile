SHELL    := bash
SHELLOPT := -Eeuo pipefail
PLATFORM ?= $(shell uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
XZ_OPT   := -9eT 0

PYTHON_VERSION   := $(shell cat PYTHON_VERSION)
PYTHON_MINOR     := $(shell PYTHON_VERSION=$(PYTHON_VERSION); echo $${PYTHON_VERSION%.*})
PYTHON_BUILD_DIR := build/python-$(PLATFORM)
PYTHON_ARCHIVE   := dist/python-$(PYTHON_VERSION)-$(PLATFORM).tar.xz
PYTHON_LIB_DIR   := lib

ifdef CI_COMMIT_TAG
CLI_FULLVER := $(CI_COMMIT_TAG)
CLI_VERSION := $(CI_COMMIT_TAG)
else
VERSION := $(shell grep "^version" pyproject.toml | sed -E 's/.*"(.*)"/\1/')
BRANCH := $(or $(CI_COMMIT_REF_NAME),$(shell git rev-parse --abbrev-ref HEAD))
COMMIT := $(or $(CI_COMMIT_SHORT_SHA),$(shell git rev-parse --short=8 HEAD))
CLI_FULLVER := $(VERSION)+$(BRANCH).$(COMMIT)
CLI_VERSION := $(subst main,latest,$(BRANCH))
endif
CLI_BUILD_DIR    := build/cli-$(PLATFORM)
CLI_BUILD_SUBDIR := $(CLI_BUILD_DIR)/lib/python$(PYTHON_MINOR)/site-packages
CLI_WHEEL_VER    := $(shell echo $(CLI_FULLVER) | tr '[:upper:]' '[:lower:]' | tr - .)
CLI_WHEEL        := dist/fw_cli-$(CLI_WHEEL_VER)-py3-none-any.whl
CLI_ARCHIVE      := dist/fw-cli-$(CLI_VERSION)-$(PLATFORM).tar.xz
PIP_INSTALL_ARGS := --no-deps --no-compile --upgrade --target $(CLI_BUILD_SUBDIR)

ifeq ($(PLATFORM),linux-x86_64)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION).*x86_64-unknown-linux-gnu-pgo%2Blto
PLATFORM_WHEEL  := manylinux_2_17_x86_64  # glibc sync w/ py-standalone and LTS
else ifeq ($(PLATFORM),linux-aarch64)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION).*aarch64-unknown-linux-gnu-lto
PLATFORM_WHEEL  := manylinux_2_17_aarch64
else ifeq ($(PLATFORM),darwin-x86_64)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION).*x86_64-apple-darwin-pgo%2Blto
PLATFORM_WHEEL  := macosx_10_12_x86_64
else ifeq ($(PLATFORM),darwin-arm64)
PLATFORM_PYTHON := cpython-$(PYTHON_VERSION).*aarch64-apple-darwin-pgo%2Blto
PLATFORM_WHEEL  := macosx_11_0_arm64
else ifeq ($(PLATFORM),windows-x86_64)
PLATFORM_PYTHON  := cpython-$(PYTHON_VERSION).*x86_64-pc-windows-msvc-shared-pgo-full
PLATFORM_WHEEL   := win_amd64
CLI_ARCHIVE      := dist/fw-cli-$(CLI_VERSION)-$(PLATFORM).zip
PYTHON_ARCHIVE   := dist/python-$(PYTHON_VERSION)-$(PLATFORM).zip
PYTHON_LIB_DIR   := Lib
CLI_BUILD_SUBDIR := $(CLI_BUILD_DIR)/Lib/site-packages
PIP_INSTALL_ARGS := --no-deps --no-compile --upgrade --target $(CLI_BUILD_SUBDIR)
else ifeq ($(PLATFORM),windows-i686)
PLATFORM_PYTHON  := cpython-$(PYTHON_VERSION).*i686-pc-windows-msvc-shared-pgo-full
PLATFORM_WHEEL   := win_amd64
CLI_ARCHIVE      := dist/fw-cli-$(CLI_VERSION)-$(PLATFORM).zip
PYTHON_ARCHIVE   := dist/python-$(PYTHON_VERSION)-$(PLATFORM).zip
PYTHON_LIB_DIR   := Lib
CLI_BUILD_SUBDIR := $(CLI_BUILD_DIR)/Lib/site-packages
PIP_INSTALL_ARGS := --no-deps --no-compile --upgrade --target $(CLI_BUILD_SUBDIR)
endif

ifeq ($(filter $(PLATFORM), linux-x86_64 linux-aarch64 darwin-x86_64 darwin-arm64), $(PLATFORM))
	PLATFORM_FAMILY := unix
else ifeq ($(filter $(PLATFORM), windows-x86_64 windows-i686), $(PLATFORM))
	PLATFORM_FAMILY := windows
else
	$(error Unsupported platform: $(PLATFORM))
endif

## Create all-platform dist/ folder
all: linux-x86_64 linux-aarch64 darwin-x86_64 darwin-arm64
	make dist test

linux-x86_64 linux-aarch64 darwin-x86_64 darwin-arm64 windows-x86_64 windows-i686:
	PLATFORM=$@ make build

build: $(PYTHON_ARCHIVE) $(CLI_ARCHIVE)  ## Build python and cli for PLATFORM

dist: $(PLATFORM)
	@echo "Building dist for $(PLATFORM) (Group: $(PLATFORM_FAMILY))"
	$(MAKE) dist-$(PLATFORM_FAMILY)

dist-windows:
	cp install.ps1 dist && cd dist; \
	sed -Ei "s/CLI_VERSION=.*/CLI_VERSION=\"$(CLI_VERSION)\"/" install.ps1; \
	SHA_CMD=`which shasum &>/dev/null && echo "shasum -a256" || echo sha256sum`; \
	for FILE in `find . -type f -name '*.zip' | sed -E 's|^./||' | sort`; do \
		$$SHA_CMD $$FILE >$$FILE.sha256; \
	done


dist-unix:
	@echo $(PLATFORM_FAMILY)
	cp install.sh dist && cd dist; \
	sed -Ei "s/CLI_VERSION=.*/CLI_VERSION=$(CLI_VERSION)/" install.sh; \
	SHA_CMD=`which shasum &>/dev/null && echo "shasum -a256" || echo sha256sum`; \
	for FILE in `find . -type f -name '*.tar.xz' | sed -E 's|^./||' | sort`; do \
		$$SHA_CMD $$FILE >$$FILE.sha256; \
	done

test: dist  ## Test cli install and --version
	rm -rf install && mkdir -p install && cp -r dist install && cd install; \
	FW_CLI_INSTALL_DIR=`pwd` ./dist/install.sh; \
	./fw-beta --version

test-windows: dist-windows ## Test cli install and --version on windows
	rm -rf install && mkdir -p install && cp -r dist install && cd install; \
	FW_CLI_INSTALL_DIR=`pwd` ./dist/install.sh; \
	./fw-beta --version

.PHONY: clean
clean:  ## Delete all files generated via make
	rm -rf build dist install
	find . -type f -name "*.pyc" -delete

help:  ## Show this help and exit
	@printf "Usage: make TARGET\n\n"
	@grep "##" Makefile | grep -v Makefile | sed -E "s/(.*):.*## (.*)/\1\t\2/;s/PLATFORM/$(PLATFORM)/"


$(PYTHON_ARCHIVE):
	mkdir -p $(PYTHON_BUILD_DIR) dist
	xh -IF https://api.github.com/repos/indygreg/python-build-standalone/releases \
		| jq -r ".[].assets[].browser_download_url" | grep $(PLATFORM_PYTHON) | head -n1 \
		>$(PYTHON_BUILD_DIR)/python-build-standalone
	xh -IF `cat $(PYTHON_BUILD_DIR)/python-build-standalone` \
		| zstd -fd | tar xC $(PYTHON_BUILD_DIR)
	cd $(PYTHON_BUILD_DIR)/python/install/$(PYTHON_LIB_DIR); \
		find . -type d \( -name test -o -name tests -o -name __pycache__ \) | xargs rm -rf; \
		python$(PYTHON_MINOR) -m compileall -bqj0 . 2>&1 | grep -v WmDefault.py || :; \
		find . -type f -name '*.py' | xargs rm -f
	rm -rf $(PYTHON_BUILD_DIR)/python/install/share
ifeq ($(PLATFORM_FAMILY),windows)
	(cd $(PYTHON_BUILD_DIR)/python/install && zip -q -r - .) > $(PYTHON_ARCHIVE)
else
	tar cJf $(PYTHON_ARCHIVE) -C $(PYTHON_BUILD_DIR)/python/install .
endif


$(CLI_ARCHIVE): $(CLI_WHEEL)
ifeq ($(PLATFORM_FAMILY),windows)
	# Install windows requirements regardless when building for windows
	sed -i 's/\(\s*and\s*\)\?platform_system == "Windows"//g' requirements.txt
endif
	mkdir -p $(CLI_BUILD_SUBDIR) dist
	poetry run pip install --upgrade pip
	poetry run pip install $(PIP_INSTALL_ARGS) $(CLI_WHEEL)
	poetry run pip install $(PIP_INSTALL_ARGS) \
		--platform=$(PLATFORM_WHEEL) \
		--python-version=$(PYTHON_VERSION) \
		--only-binary=:all: \
		--requirement=requirements.txt
	cd $(CLI_BUILD_SUBDIR); \
		find . -type d \( -name test -o -name tests -o -name __pycache__ \) | xargs rm -rf; \
		python$(PYTHON_MINOR) -m compileall -bqj0 . 2>&1 | grep -v WmDefault.py || :; \
		find . -type f -name '*.py' | xargs rm -f
	cp PYTHON_VERSION $(CLI_BUILD_DIR)/PYTHON_VERSION

ifeq ($(PLATFORM_FAMILY),windows)
	(cd $(CLI_BUILD_DIR) && zip -q -r - .) > $(CLI_ARCHIVE)
else
	tar cJf $(CLI_ARCHIVE) -C $(CLI_BUILD_DIR) .
endif

$(CLI_WHEEL):
	sed -Ei.bkp "s/^version.*/version = \"$(CLI_FULLVER)\"/" pyproject.toml
	poetry build --format wheel
	mv pyproject.toml.bkp pyproject.toml
