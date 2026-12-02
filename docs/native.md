# Native servers

[Documentation](README.md)

ElephC compiles the same shared application sources into a native HTTP executable. Phex chooses the entry point and lifetime through explicit server configuration.

## On this page

- [Compiler requirements](#compiler-requirements)
- [Project compiler version](#project-compiler-version)
- [Choose a lifecycle](#choose-a-lifecycle)
- [Build and start](#build-and-start)
- [Composer scripts in existing applications](#composer-scripts-in-existing-applications)
- [Startup options](#startup-options)
- [Startup and shutdown](#startup-and-shutdown)
- [Deploy the artifact](#deploy-the-artifact)
- [Quota recycling](#quota-recycling)

## Compiler requirements

The default request lifecycle works with release ElephC 0.27.6. Application lifecycle requires a compiler whose help includes `--web-lifecycle`; the compatibility matrix targets the precompiled release SDK 0.27.10 for this mode.
Phex selects the source compilation syntax from the SDK's help. When invoking
ElephC 0.27.10 directly, use `elephc build` before the compilation flags.
Phex CI downloads official release archives and checks their SHA-256 and required
runtime libraries. It never compiles ElephC from source.

Inspect your SDK:

```sh
elephc --version
elephc --help
elephc --print-capabilities
```

Use the compiler together with its required runtime bridge archives. An executable copied without its SDK archives may type-check code but fail at linking. Database applications need the PDO bridge. The supported capability command is `--print-capabilities`.

## Project compiler version

The application skeleton includes `.elephc-version`, pinned to `0.27.10`. With
[elvm](https://github.com/getelephc/elvm) installed and its `elephc` shim on
`PATH`, run the following from **your application directory**:

```sh
elvm install
elvm current
elephc --version
```

`elvm install` downloads the pinned release SDK. The version reported by
`elvm current` and `elephc --version` should be `0.27.10`. Selection through the
project file leaves the global compiler default unchanged. PHP development
does not require elvm or an installed compiler.

Phex invokes `elephc` from the application root, so the elvm shim reads this
project pin during `composer build:native`. To change it, run `elvm use VERSION`,
then `elvm install`, and commit the updated `.elephc-version`.

The file is interpreted by elvm. A directly installed compiler on `PATH` does
not read it. elvm's `ELEPHC_VERSION` environment variable takes precedence over
the project file. To select an explicit SDK for a Phex build, use:

```sh
PHEX_ELEPHC=/absolute/path/to/elephc composer build:native
```

An explicit `PHEX_ELEPHC` path bypasses the shim when it points directly to an
SDK executable.

## Choose a lifecycle

In **your application's** `config/server.php`, retain its standard PHP header and return:

```php
use Phex\Build\Config\NativeLifecycle;
use Phex\Build\Config\NativeServerConfig;

return new NativeServerConfig(
    lifecycle: NativeLifecycle::Application,
    listen: '127.0.0.1:3131',
    workers: 4,
    maxRequests: 1000,
);
```

`Request` is the default. It creates/closes the application container per request. `Application` retains one container per worker while creating a fresh request scope for every dispatch. See [Lifecycle](lifecycle.md#choose-the-host-lifetime) before retaining mutable services.

Phex checks application-lifecycle capability during compilation and reports an unsupported SDK. The configured application mode uses native worker isolation. Other low-level ElephC isolation modes are separate compiler/server capabilities, not fields in `NativeServerConfig`.

## Build and start

From **your application directory**, with the selected SDK installed:

```sh
composer serve:native
```

If no executable or successful lifecycle marker exists, an interactive terminal
shows:

```text
The native server has not been compiled.
Compile the native server now? [y/N]
```

Answer `y` or `yes` to compile and start. Press Enter to leave the server stopped.
A changed lifecycle also offers a new build. An existing valid executable starts
directly; a missing shell launcher can be regenerated without recompilation.

Use an explicit build after changing source code:

```sh
composer serve:native -- --build
```

`--build` recompiles before starting, including when a binary already exists.
Noninteractive startup never asks a question: it starts an existing build or
exits with instructions. Use `--build` for noninteractive compilation and startup.

For a separate build and standalone startup:

```sh
composer build:native
./var/build/start --listen 127.0.0.1:3131 --workers 1
```

The compile command generates `var/build/server.php`, invokes ElephC and writes `server.lifecycle` only after success. The wrapper includes `native/main.php` for request lifecycle or `native/application.php` for application lifecycle.

The executable serves HTTP directly. A reverse proxy is an optional deployment layer; account for that extra hop when [comparing performance](benchmarks.md).

The default native address is **http://127.0.0.1:3131/**. PHP development and
generated PHP examples use port `3130`, so the two targets can run together.

## Composer scripts in existing applications

The native Composer callbacks require framework `0.1.2` or newer. After updating
your dependency to a version containing them, set these entries in your
application's `composer.json`:

```json
{
    "scripts": {
        "serve:native": "Phex\\Console\\ComposerScripts::serveNative",
        "build:native": "Phex\\Console\\ComposerScripts::buildNative"
    }
}
```

Keep your other scripts. Framework updates leave application-owned Composer
entries in place. The callbacks report the original compiler diagnostic and
return failure to Composer without adding a generic script-error summary.
The standalone `var/build/start` remains available for deployment with the
compiled artifacts and a POSIX shell.

## Startup options

The launcher applies explicit arguments first, then environment values, then defaults from server configuration:

```sh
PHEX_LISTEN=0.0.0.0:3131 PHEX_WORKERS=8 ./var/build/start
./var/build/start --workers 2 --max-requests 500 -- --access-log
```

Pass additional native-server flags after `--`. Workers must be positive; max requests must be nonnegative. Zero disables quota recycling, so choose it only with an understood memory/lifetime policy for your workload.

Changing lifecycle requires recompilation. Changing only configured listen/worker/quota defaults needs `composer build` and a launcher restart. Environment/argument overrides need only a restart. The launcher refuses a lifecycle mismatch between its generated configuration and the last successful binary.

## Startup and shutdown

Application containers initialize after fork and close during graceful worker shutdown/recycling. Invalid application settings fail bootstrap before traffic is accepted; no request correlation ID exists yet. Normal request failures close request resources and leave the application container alive.

Worker-local memory is independent. Eight workers have eight containers and, for the example database binding, eight physical database connections. Share durable data through external storage rather than relying on an in-memory repository.

## Deploy the artifact

Deploy `server`, `server.lifecycle` and `start` together for launcher startup. The launcher requires a POSIX shell and `dirname`; the executable can also be started directly with its native options. Runtime HTTP execution needs no PHP or Composer.

The Phex launcher applies the configured address and port. When starting the
executable directly, pass the address explicitly to keep the same endpoint:

```sh
./var/build/server --listen 127.0.0.1:3131 --workers 1
```

Keep the platform/architecture and system dependency requirements of the SDK in mind, and supply runtime environment values, database files and other application data separately. A native binary is not a universal cross-platform package.

## Quota recycling

Connection refusals or resets were observed with the `9419f7ac` SDK when quota-limited workers were replaced, including when multiple workers reached their quota together. The database integration test retries idempotent reads within a time limit during worker recycling. Applications need their own retry policy.

Treat continuity across worker replacement as a runtime limitation when selecting a deployment/recycling policy. It is separate from transaction cleanup, which is covered by the PHP/native application tests.

---

[Previous: Deploy on PHP](deployment.md) | [Next: Testing](testing.md)
