<?php
/**
 * Allowlist checks for proxy.php. Does not call the network.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

declare(strict_types=1);

$proxy = file_get_contents(dirname(__DIR__) . '/proxy.php');
if ($proxy === false) {
    fwrite(STDERR, "proxy.php missing\n");
    exit(1);
}

$needles = [
    'api.adsb.lol',
    'api.airplanes.live',
    'opensky-network.org',
    'auth.opensky-network.org',
    'api.adsbdb.com',
    'Unknown operation',
    'Upstream host is not allowed',
];
foreach ($needles as $needle) {
    if (!str_contains($proxy, $needle)) {
        fwrite(STDERR, "proxy.php missing expected text: $needle\n");
        exit(1);
    }
}

if (preg_match('/\$_GET\[.url.\]|\$_REQUEST\[.url.\]|file_get_contents\(\s*\$_/', $proxy)) {
    fwrite(STDERR, "proxy.php looks like an open proxy\n");
    exit(1);
}

echo "proxy allowlist checks passed\n";
