# DLO Foundation Models helper

This is a deliberately small macOS-only probe for Apple Foundation Models. It
checks runtime availability and, when available, performs one classification
and filename suggestion using the on-device model.

From this directory:

```sh
swift run
```

For a production-style build, use `swift build -c release` and point DLO at
the resulting executable when the helper is not next to the Python package:

```sh
export DLO_FOUNDATION_MODEL_HELPER="$PWD/.build/release/dlo-foundation-model"
dlo organize --ai --dry-run
```

The helper does not move, rename, or inspect files. It is only a first-step
smoke test for the future `dlo --ai` integration.
