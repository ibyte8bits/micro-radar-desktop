<?php
/**
 * Optional same-origin proxy for ADS-B APIs that block browser CORS.
 *
 * Strict allowlist of upstream hosts and operations. This is not an open proxy.
 * OpenSky client secrets may be posted here from the user's device; they are
 * forwarded to OpenSky and never written to disk or logs.
 *
 * Micro Radar Web
 * Copyright (C) 2026 Ken Stephens
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3 of the License.
 */

declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

const ALLOWED_HOSTS = [
    'api.adsb.lol',
    'api.airplanes.live',
    'opensky-network.org',
    'auth.opensky-network.org',
    'api.adsbdb.com',
];

const USER_AGENT = 'micro-radar-web/1.0 (static flight tracker)';
const TIMEOUT_S = 15;

function fail(int $status, string $message): void
{
    http_response_code($status);
    echo json_encode(['error' => $message], JSON_UNESCAPED_SLASHES);
    exit;
}

function query_float(string $key, float $min, float $max): float
{
    if (!isset($_GET[$key]) || !is_numeric($_GET[$key])) {
        fail(400, "Missing or invalid $key");
    }
    $value = (float) $_GET[$key];
    if ($value < $min || $value > $max) {
        fail(400, "$key out of range");
    }
    return $value;
}

function query_callsign(): string
{
    $raw = strtoupper(trim((string) ($_GET['callsign'] ?? '')));
    if ($raw === '' || !preg_match('/^[A-Z0-9]{2,8}$/', $raw)) {
        fail(400, 'Invalid callsign');
    }
    return $raw;
}

function host_allowed(string $url): bool
{
    $parts = parse_url($url);
    if (!is_array($parts)) {
        return false;
    }
    $scheme = strtolower((string) ($parts['scheme'] ?? ''));
    $host = strtolower((string) ($parts['host'] ?? ''));
    return $scheme === 'https' && in_array($host, ALLOWED_HOSTS, true);
}

function upstream_request(string $method, string $url, array $headers = [], ?string $body = null): array
{
    if (!host_allowed($url)) {
        fail(400, 'Upstream host is not allowed');
    }

    $headerLines = ['Accept: application/json', 'User-Agent: ' . USER_AGENT];
    foreach ($headers as $name => $value) {
        $headerLines[] = $name . ': ' . $value;
    }

    if (function_exists('curl_init')) {
        $ch = curl_init($url);
        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_HEADER => true,
            CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_TIMEOUT => TIMEOUT_S,
            CURLOPT_HTTPHEADER => $headerLines,
            CURLOPT_PROTOCOLS => CURLPROTO_HTTPS,
        ]);
        if ($body !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
        }
        $raw = curl_exec($ch);
        if ($raw === false) {
            $err = curl_error($ch);
            curl_close($ch);
            fail(502, 'Upstream request failed');
        }
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $headerSize = (int) curl_getinfo($ch, CURLINFO_HEADER_SIZE);
        curl_close($ch);
        $rawHeaders = substr($raw, 0, $headerSize);
        $rawBody = substr($raw, $headerSize);
        return [$status, $rawHeaders, $rawBody];
    }

    $context = stream_context_create([
        'http' => [
            'method' => $method,
            'header' => implode("\r\n", $headerLines),
            'content' => $body ?? '',
            'timeout' => TIMEOUT_S,
            'follow_location' => 0,
            'ignore_errors' => true,
        ],
        'ssl' => [
            'verify_peer' => true,
            'verify_peer_name' => true,
        ],
    ]);
    $rawBody = @file_get_contents($url, false, $context);
    if ($rawBody === false) {
        fail(502, 'Upstream request failed');
    }
    $status = 502;
    $rawHeaders = '';
    if (isset($http_response_header) && is_array($http_response_header)) {
        $rawHeaders = implode("\r\n", $http_response_header);
        if (preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
            $status = (int) $m[1];
        }
    }
    return [$status, $rawHeaders, $rawBody];
}

function emit_upstream(int $status, string $rawHeaders, string $rawBody): void
{
    http_response_code($status > 0 ? $status : 502);
    foreach (['Retry-After', 'X-Rate-Limit-Retry-After-Seconds', 'X-Rate-Limit-Remaining'] as $name) {
        if (preg_match('/^' . preg_quote($name, '/') . ':\s*(.+)$/mi', $rawHeaders, $m)) {
            header($name . ': ' . trim($m[1]));
        }
    }
    echo $rawBody;
    exit;
}

$op = strtolower(trim((string) ($_GET['op'] ?? '')));
$method = strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'));

if ($op === 'ping') {
    echo json_encode(['ok' => true, 'proxy' => 'micro-radar-web']);
    exit;
}

if ($op === 'adsblol') {
    if ($method !== 'GET') {
        fail(405, 'GET required');
    }
    $lat = query_float('lat', -90.0, 90.0);
    $lon = query_float('lon', -180.0, 180.0);
    $radius = query_float('radius', 1.0, 250.0);
    $url = sprintf(
        'https://api.adsb.lol/v2/lat/%.4f/lon/%.4f/dist/%.0f',
        $lat,
        $lon,
        $radius
    );
    [$status, $headers, $body] = upstream_request('GET', $url);
    emit_upstream($status, $headers, $body);
}

if ($op === 'airplanes') {
    if ($method !== 'GET') {
        fail(405, 'GET required');
    }
    $lat = query_float('lat', -90.0, 90.0);
    $lon = query_float('lon', -180.0, 180.0);
    $radius = query_float('radius', 1.0, 250.0);
    $url = sprintf(
        'https://api.airplanes.live/v2/point/%.4f/%.4f/%.0f',
        $lat,
        $lon,
        $radius
    );
    $headers = [];
    $apiKey = trim((string) ($_SERVER['HTTP_X_API_KEY'] ?? ''));
    if ($apiKey !== '' && strlen($apiKey) < 200) {
        $headers['X-API-Key'] = $apiKey;
    }
    [$status, $rawHeaders, $body] = upstream_request('GET', $url, $headers);
    emit_upstream($status, $rawHeaders, $body);
}

if ($op === 'opensky') {
    if ($method !== 'GET') {
        fail(405, 'GET required');
    }
    $lamin = query_float('lamin', -90.0, 90.0);
    $lomin = query_float('lomin', -180.0, 180.0);
    $lamax = query_float('lamax', -90.0, 90.0);
    $lomax = query_float('lomax', -180.0, 180.0);
    $url = 'https://opensky-network.org/api/states/all?' . http_build_query([
        'lamin' => sprintf('%.4f', $lamin),
        'lomin' => sprintf('%.4f', $lomin),
        'lamax' => sprintf('%.4f', $lamax),
        'lomax' => sprintf('%.4f', $lomax),
        'extended' => '1',
    ]);
    $headers = [];
    $auth = trim((string) ($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? ''));
    if ($auth === '' && function_exists('apache_request_headers')) {
        $incoming = apache_request_headers();
        if (is_array($incoming)) {
            foreach ($incoming as $name => $value) {
                if (strtolower((string) $name) === 'authorization') {
                    $auth = trim((string) $value);
                    break;
                }
            }
        }
    }
    if ($auth !== '' && preg_match('/^Bearer\s+\S+$/', $auth)) {
        $headers['Authorization'] = $auth;
    }
    [$status, $rawHeaders, $body] = upstream_request('GET', $url, $headers);
    emit_upstream($status, $rawHeaders, $body);
}

if ($op === 'opensky_token') {
    if ($method !== 'POST') {
        fail(405, 'POST required');
    }
    $raw = file_get_contents('php://input') ?: '';
    $payload = json_decode($raw, true);
    if (!is_array($payload)) {
        fail(400, 'JSON body required');
    }
    $clientId = trim((string) ($payload['client_id'] ?? ''));
    $clientSecret = trim((string) ($payload['client_secret'] ?? ''));
    if ($clientId === '' || $clientSecret === '' || strlen($clientId) > 200 || strlen($clientSecret) > 200) {
        fail(400, 'client_id and client_secret required');
    }
    $body = http_build_query([
        'grant_type' => 'client_credentials',
        'client_id' => $clientId,
        'client_secret' => $clientSecret,
    ]);
    [$status, $rawHeaders, $resp] = upstream_request(
        'POST',
        'https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token',
        ['Content-Type' => 'application/x-www-form-urlencoded'],
        $body
    );
    emit_upstream($status, $rawHeaders, $resp);
}

if ($op === 'routeset') {
    if ($method !== 'POST') {
        fail(405, 'POST required');
    }
    $raw = file_get_contents('php://input') ?: '';
    $payload = json_decode($raw, true);
    if (!is_array($payload) || !isset($payload['planes']) || !is_array($payload['planes'])) {
        fail(400, 'planes array required');
    }
    if (count($payload['planes']) < 1 || count($payload['planes']) > 8) {
        fail(400, 'planes must contain 1 to 8 items');
    }
    $planes = [];
    foreach ($payload['planes'] as $plane) {
        if (!is_array($plane)) {
            fail(400, 'invalid plane');
        }
        $callsign = strtoupper(trim((string) ($plane['callsign'] ?? '')));
        if ($callsign === '' || !preg_match('/^[A-Z0-9]{2,8}$/', $callsign)) {
            fail(400, 'invalid callsign');
        }
        $lat = isset($plane['lat']) && is_numeric($plane['lat']) ? (float) $plane['lat'] : 0.0;
        $lng = isset($plane['lng']) && is_numeric($plane['lng']) ? (float) $plane['lng'] : 0.0;
        if ($lat < -90 || $lat > 90 || $lng < -180 || $lng > 180) {
            fail(400, 'invalid coordinates');
        }
        $planes[] = ['callsign' => $callsign, 'lat' => $lat, 'lng' => $lng];
    }
    $body = json_encode(['planes' => $planes]);
    [$status, $rawHeaders, $resp] = upstream_request(
        'POST',
        'https://api.adsb.lol/api/0/routeset',
        ['Content-Type' => 'application/json'],
        $body
    );
    emit_upstream($status, $rawHeaders, $resp);
}

if ($op === 'adsbdb') {
    if ($method !== 'GET') {
        fail(405, 'GET required');
    }
    $callsign = query_callsign();
    $url = 'https://api.adsbdb.com/v0/callsign/' . rawurlencode($callsign);
    [$status, $rawHeaders, $body] = upstream_request('GET', $url);
    emit_upstream($status, $rawHeaders, $body);
}

fail(400, 'Unknown operation');
