<?php

/**
 * Offers compilation before local native startup and forwards options to the standalone
 * server launcher.
 *
 * @package Phex
 * @link https://github.com/getphex/framework
 * @license MIT
 * @copyright Vincenzo Petrucci (Illegal Studio)
 */

declare(strict_types=1);

namespace Phex\Console;

use Phex\Build\Compiler\ApplicationConfig;
use Phex\Build\Compiler\ArtifactWriter;
use Phex\Build\Compiler\NativeCompiler;
use Phex\Build\Emitter\NativeLauncherEmitter;
use RuntimeException;

final class NativeServer
{
    public function __construct(private readonly NativeCompiler $compiler) {}

    /** @param list<string> $arguments */
    public function run(ApplicationConfig $config, array $arguments = [], bool $interactive = true): int
    {
        $build = ($arguments[0] ?? null) === '--build';
        if ($build) {
            array_shift($arguments);
        }
        if (($arguments[0] ?? null) === '--') {
            array_shift($arguments);
        }
        $root = realpath($config->root);
        if ($root === false || !is_dir($root)) {
            throw new RuntimeException('The application root does not exist: '.$config->root);
        }
        $directory = $root.'/var/build';
        $reason = null;
        if (!is_file($directory.'/server') || !is_executable($directory.'/server')) {
            $reason = 'The native server has not been compiled.';
        } elseif (!is_file($directory.'/server.lifecycle')) {
            $reason = 'The native build is incomplete: its lifecycle marker is missing.';
        } elseif (!is_readable($directory.'/server.lifecycle')) {
            throw new RuntimeException('Cannot read var/build/server.lifecycle. Check its permissions or rebuild with composer build:native.');
        } else {
            $lifecycle = file_get_contents($directory.'/server.lifecycle');
            if ($lifecycle === false || trim($lifecycle) !== $config->server->lifecycle->value) {
                $reason = 'The native lifecycle has changed since the last build.';
            }
        }
        if (!$build && $reason !== null) {
            fwrite(STDERR, $reason."\n");
            if (!$interactive || !stream_isatty(STDIN)) {
                throw new RuntimeException("Run composer build:native first, or composer serve:native -- --build to compile and start.");
            }
            fwrite(STDERR, 'Compile the native server now? [y/N] ');
            $answer = fgets(STDIN);
            if ($answer === false || !in_array(strtolower(trim($answer)), ['y', 'yes'], true)) {
                throw new RuntimeException('Server not started. Run composer build:native when you are ready.');
            }
            $build = true;
        }
        if ($build) {
            fwrite(STDOUT, "Compiling the native server...\n");
            $this->compiler->compile($config);
        } elseif (!is_file($directory.'/start') || !is_executable($directory.'/start')) {
            ArtifactWriter::write($directory.'/start', (new NativeLauncherEmitter())->emit($config->server), 0755);
        }
        $process = proc_open([$directory.'/start', ...$arguments], [0 => STDIN, 1 => STDOUT, 2 => STDERR], $pipes, $root);
        if (!is_resource($process)) {
            throw new RuntimeException('Cannot start the native server. Check permissions on var/build/start and var/build/server.');
        }

        return proc_close($process);
    }
}
