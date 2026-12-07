<?php

namespace App\Services;

use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use InvalidArgumentException;
use Throwable;

/**
 * Dispatches downlink control webhooks from Laravel 11 to Node-RED for MQTT QoS 1 delivery.
 */
class DownlinkService
{
    public const CHANNELS = ['thresholds', 'schedule', 'mode', 'override'];

    /**
     * @param  array<string, mixed>  $payload
     * @return array{ok: bool, status: int|null, latency_ms: float, response: array<string, mixed>|null, error: string|null}
     */
    public function dispatch(string $nodeCode, string $channel, array $payload): array
    {
        if (!in_array($channel, self::CHANNELS, true)) {
            throw new InvalidArgumentException("Unsupported downlink channel: {$channel}");
        }

        $url = (string) config('services.nodered.webhook_url', 'http://nodered:1880/downlink');
        $startedAt = microtime(true);

        try {
            $response = Http::timeout(5)
                ->acceptJson()
                ->post($url, [
                    'node_id' => $nodeCode,
                    'channel' => $channel,
                    'payload' => $payload,
                ]);

            $latencyMs = round((microtime(true) - $startedAt) * 1000, 3);

            Log::info('Downlink webhook dispatched', [
                'node_id' => $nodeCode,
                'channel' => $channel,
                'http_status' => $response->status(),
                'latency_ms' => $latencyMs,
            ]);

            return [
                'ok' => $response->successful(),
                'status' => $response->status(),
                'latency_ms' => $latencyMs,
                'response' => $response->json(),
                'error' => $response->successful() ? null : $response->body(),
            ];
        } catch (Throwable $e) {
            $latencyMs = round((microtime(true) - $startedAt) * 1000, 3);

            Log::warning('Downlink webhook failed', [
                'node_id' => $nodeCode,
                'channel' => $channel,
                'latency_ms' => $latencyMs,
                'error' => $e->getMessage(),
            ]);

            return [
                'ok' => false,
                'status' => null,
                'latency_ms' => $latencyMs,
                'response' => null,
                'error' => $e->getMessage(),
            ];
        }
    }
}
