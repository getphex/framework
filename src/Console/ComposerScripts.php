<?php

/**
 * Integrates native build and startup commands with Composer while reporting each
 * failure once through its original diagnostic.
 *
 * @package Phex
 * @link https://github.com/getphex/framework
 * @license MIT
 * @copyright Vincenzo Petrucci (Illegal Studio)
 */

declare(strict_types=1);

namespace Phex\Console;

use Composer\Script\Event;
use Phex\Build\Compiler\ApplicationConfig;
use Phex\Build\Compiler\NativeCompiler;
use RuntimeException;
use Throwable;

final class ComposerScripts
{
    public static function buildNative(Event $event): bool
    {
        return self::run($event, false);
    }

    public static function serveNative(Event $event): bool
    {
        return self::run($event, true);
    }

    private static function run(Event $event, bool $serve): bool
    {
        try {
            $root = getcwd();
            if ($root === false) {
                throw new RuntimeException('Cannot locate your application directory. Run this command from your Phex application.');
            }
            $path = $root.'/config/build.php';
            if (!is_file($path) || !is_readable($path)) {
                throw new RuntimeException('Cannot read config/build.php. Run this command from your Phex application directory.');
            }
            $config = require $path;
            if (!$config instanceof ApplicationConfig) {
                throw new RuntimeException('config/build.php must return a Phex ApplicationConfig for native commands.');
            }
            $arguments = [];
            foreach ($event->getArguments() as $argument) {
                if (!is_string($argument)) {
                    throw new RuntimeException('Native command arguments must be strings.');
                }
                $arguments[] = $argument;
            }
            $selected = getenv('PHEX_ELEPHC', true);
            $compiler = new NativeCompiler($selected === false ? 'elephc' : $selected);
            if ($serve) {
                $success = (new NativeServer($compiler))->run($config, $arguments, $event->getIO()->isInteractive()) === 0;
                if (!$success) {
                    $event->stopPropagation();
                }

                return $success;
            }
            if ($arguments !== []) {
                throw new RuntimeException('composer build:native takes no arguments. Use composer serve:native -- --build to compile and start.');
            }
            fwrite(STDOUT, 'Native HTTP executable: '.$compiler->compile($config)."\n");

            return true;
        } catch (Throwable $error) {
            fwrite(STDERR, $error->getMessage()."\n");
            $event->stopPropagation();

            return false;
        }
    }
}
