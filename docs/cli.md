# CLI reference

[Documentation](README.md)

The installed `phex` command creates applications, builds generated PHP and compiles native HTTP servers. A generated application's Composer scripts call that installed CLI.

## On this page

- [Framework checkout commands](#framework-checkout-commands)
- [Application commands](#application-commands)
- [Compiler selection](#compiler-selection)
- [Runtime launch options](#runtime-launch-options)
- [Exit failures](#exit-failures)

## Framework checkout commands

Run from the framework repository root:

```sh
php bin/phex --help
php bin/phex new ../my-app --local
```

`--local` adds an explicit Composer path repository pointing at this checkout, with mirroring rather than a runtime symlink. Without that option the template requires the package through its ordinary dependency declaration; a matching package version must be available through configured repositories.

Creation refuses an existing destination. After creating a project, run `composer install` inside it.

## Application commands

Run inside a created application:

| Command | Effect |
| --- | --- |
| `composer serve` | PHP development server on `127.0.0.1:3130`, no build required |
| `composer build` | Generate container, bootstraps and launcher |
| `composer build:native` | Generate and compile the selected native lifecycle |
| `composer serve:native` | Start native HTTP on `127.0.0.1:3131`; offer compilation when no valid native build exists |
| `composer serve:native -- --build` | Compile and start native HTTP, including after source changes |

The underlying installed commands are:

```sh
vendor/bin/phex build config/build.php
vendor/bin/phex compile config/build.php
vendor/bin/phex serve:native config/build.php
```

`build` accepts an `ApplicationConfig` or the lower-level `BuildConfig` for a container-only artifact. `compile` requires `ApplicationConfig`. Configuration files are trusted PHP loaded by the build host.

`serve:native` requires `ApplicationConfig`. It checks the executable and lifecycle
marker. An interactive terminal offers compilation, with `[y/N]` defaulting to
decline. After acceptance, a successful build starts the server. A failed build
reports its diagnostic and leaves the server stopped.

With `composer --no-interaction serve:native` or redirected input, a missing build
produces instructions and a nonzero exit status. Use `--build` explicitly to
compile and start without a question. It also rebuilds an existing binary.
Pass it before server options:

```sh
composer serve:native -- --build --workers 2
vendor/bin/phex serve:native config/build.php --build -- --workers 2
```

The skeleton uses `Phex\Console\ComposerScripts::buildNative` and
`Phex\Console\ComposerScripts::serveNative` for its native Composer scripts.
These callbacks require framework `0.1.2` or newer and preserve a failed command's
nonzero status while reporting the useful diagnostic once. Updating an existing
application's framework dependency keeps its own Composer scripts unchanged;
see [Native servers](native.md#composer-scripts-in-existing-applications).

## Compiler selection

```sh
PHEX_ELEPHC=/absolute/path/to/elephc composer build:native
```

This selects the compiler executable for the native build. `composer build` needs PHP and Composer but does not need an installed compiler.

For framework compatibility scripts, `elephc` is also used through `PATH`. `PHEX_ELEPHC` is not a universal replacement for every tool's own compiler-selection mechanism; check each command's documented option.

## Runtime launch options

The generated `var/build/start` supports `--listen`, `--workers` and `--max-requests`, with both separated and `=` forms. It also reads `PHEX_LISTEN`, `PHEX_WORKERS` and `PHEX_MAX_REQUESTS`. Explicit arguments override environment values and configured defaults.

```sh
./var/build/start --workers=2 --max-requests 500
```

Additional native options can follow `--`. See [Native servers](native.md#startup-options) for lifecycle changes and artifact consistency.

For local startup through Composer:

```sh
composer serve:native -- --workers 2 -- --access-log
```

## Exit failures

Invalid arguments, configuration errors, failed graph validation and failed compilation return a nonzero exit status with a diagnostic on stderr. Use that exit status in build automation. The native compiler removes stale executable success artifacts when compilation fails; application build validation preserves previous valid generated application output.

---

[Previous: Testing](testing.md) | [Next: Troubleshooting](troubleshooting.md)
