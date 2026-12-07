<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Models\ActuationLog;
use App\Models\Node;
use App\Services\AlertEvaluationService;
use App\Services\NodeResolverService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

/**
 * High-throughput REST ingestion endpoints for Direct HTTP baseline and Node-RED MQTT micro-batching.
 */
class IngestionController extends Controller
{
    private const VALID_TRIGGERS = [
        ActuationLog::TRIGGER_AI_AUTO,
        ActuationLog::TRIGGER_SCHEDULED,
        ActuationLog::TRIGGER_MANUAL_OVERRIDE,
    ];

    public function __construct(
        private readonly NodeResolverService $nodeResolver,
        private readonly AlertEvaluationService $alertEvaluator,
    ) {}

    public function direct(Request $request): JsonResponse
    {
        $payload = $request->json()->all();
        if (empty($payload)) {
            $payload = $request->all();
        }

        $nodeCode = isset($payload['node_id']) ? trim((string) $payload['node_id']) : '';
        if ($nodeCode === '') {
            return response()->json(['message' => 'The node_id field is required.'], 422);
        }

        $nodeId = $this->nodeResolver->resolveId($nodeCode);
        if ($nodeId === null) {
            return response()->json(['message' => "Unknown or inactive node_id: {$nodeCode}"], 422);
        }

        $triggeredBy = (string) ($payload['triggered_by'] ?? ActuationLog::TRIGGER_AI_AUTO);
        if (!in_array($triggeredBy, self::VALID_TRIGGERS, true)) {
            return response()->json(['message' => 'Invalid triggered_by value.'], 422);
        }

        $txTsMs = $this->normalizeTimestampMs($payload['ts'] ?? null);
        $recordedAt = $this->formatTimestampMs($txTsMs);
        $runTag = isset($payload['run_tag']) && $payload['run_tag'] !== ''
            ? substr((string) $payload['run_tag'], 0, 64)
            : null;
        $noderedDelayMs = isset($payload['nodered_delay_ms']) && is_numeric($payload['nodered_delay_ms'])
            ? (float) $payload['nodered_delay_ms']
            : null;

        $sensorRow = [
            'node_id' => $nodeId,
            'pH' => $this->nullableFloat($payload['pH'] ?? null),
            'tds' => $this->nullableFloat($payload['tds'] ?? null),
            'water_temp' => $this->nullableFloat($payload['water_temp'] ?? null),
            'air_temp' => $this->nullableFloat($payload['air_temp'] ?? null),
            'humidity' => $this->nullableFloat($payload['humidity'] ?? null),
            'recorded_at' => $recordedAt,
            'tx_ts_ms' => $txTsMs,
            'rx_ts_ms' => 0,
            'nodered_delay_ms' => $noderedDelayMs,
            'run_tag' => $runTag,
        ];

        $actuationRow = [
            'node_id' => $nodeId,
            'actuator_type' => substr((string) ($payload['actuator_type'] ?? 'IDLE'), 0, 64),
            'action_state' => substr((string) ($payload['action_state'] ?? 'OFF'), 0, 32),
            'duration' => (int) ($payload['duration'] ?? 0),
            'triggered_by' => $triggeredBy,
            'recorded_at' => $recordedAt,
            'run_tag' => $runTag,
        ];

        $rxMs = DB::transaction(function () use ($sensorRow, $actuationRow): int {
            $rx = (int) floor(microtime(true) * 1000);
            $sensorRow['rx_ts_ms'] = $rx;
            DB::table('sensor_logs')->insert($sensorRow);
            DB::table('actuation_logs')->insert($actuationRow);

            return $rx;
        });

        $skipAlerts = $runTag !== null || str_starts_with($nodeCode, 'sim_');
        if (!$skipAlerts) {
            DB::table('nodes')->where('id', $nodeId)->update(['last_seen_at' => now()]);
            $this->alertEvaluator->evaluateTelemetry($nodeId, $sensorRow, $actuationRow);
        }

        return response()->json([
            'status' => 'ok',
            'persisted' => 1,
            'rx_ts_ms' => $rxMs,
        ], 201);
    }

    public function batch(Request $request): JsonResponse
    {
        $raw = $request->json()->all();
        if (isset($raw['items']) && is_array($raw['items'])) {
            $items = $raw['items'];
        } else {
            $items = $raw;
        }

        if (!is_array($items) || empty($items) || !array_is_list($items)) {
            return response()->json(['message' => 'Request body must be a non-empty JSON array.'], 422);
        }

        $codes = [];
        foreach ($items as $item) {
            if (!is_array($item) || empty($item['node_id'])) {
                return response()->json(['message' => 'Every batch item must contain node_id.'], 422);
            }
            $codes[] = trim((string) $item['node_id']);
        }

        $nodeMap = $this->nodeResolver->resolveMany($codes);
        foreach (array_unique($codes) as $code) {
            if (!isset($nodeMap[$code])) {
                return response()->json(['message' => "Unknown or inactive node_id in batch: {$code}"], 422);
            }
        }

        $sensorBatch = [];
        $actuationBatch = [];
        $physicalChecks = [];

        foreach ($items as $item) {
            $nodeCode = trim((string) $item['node_id']);
            $nodeId = $nodeMap[$nodeCode];
            $triggeredBy = (string) ($item['triggered_by'] ?? ActuationLog::TRIGGER_AI_AUTO);
            if (!in_array($triggeredBy, self::VALID_TRIGGERS, true)) {
                $triggeredBy = ActuationLog::TRIGGER_AI_AUTO;
            }

            $txTsMs = $this->normalizeTimestampMs($item['ts'] ?? null);
            $recordedAt = $this->formatTimestampMs($txTsMs);
            $runTag = isset($item['run_tag']) && $item['run_tag'] !== ''
                ? substr((string) $item['run_tag'], 0, 64)
                : null;
            $noderedDelayMs = isset($item['nodered_delay_ms']) && is_numeric($item['nodered_delay_ms'])
                ? (float) $item['nodered_delay_ms']
                : null;

            $sensorRow = [
                'node_id' => $nodeId,
                'pH' => $this->nullableFloat($item['pH'] ?? null),
                'tds' => $this->nullableFloat($item['tds'] ?? null),
                'water_temp' => $this->nullableFloat($item['water_temp'] ?? null),
                'air_temp' => $this->nullableFloat($item['air_temp'] ?? null),
                'humidity' => $this->nullableFloat($item['humidity'] ?? null),
                'recorded_at' => $recordedAt,
                'tx_ts_ms' => $txTsMs,
                'rx_ts_ms' => 0,
                'nodered_delay_ms' => $noderedDelayMs,
                'run_tag' => $runTag,
            ];

            $actuationRow = [
                'node_id' => $nodeId,
                'actuator_type' => substr((string) ($item['actuator_type'] ?? 'IDLE'), 0, 64),
                'action_state' => substr((string) ($item['action_state'] ?? 'OFF'), 0, 32),
                'duration' => (int) ($item['duration'] ?? 0),
                'triggered_by' => $triggeredBy,
                'recorded_at' => $recordedAt,
                'run_tag' => $runTag,
            ];

            $sensorBatch[] = $sensorRow;
            $actuationBatch[] = $actuationRow;

            if ($runTag === null && !str_starts_with($nodeCode, 'sim_')) {
                $physicalChecks[] = [$nodeId, $sensorRow, $actuationRow];
            }
        }

        $rxMs = DB::transaction(function () use ($sensorBatch, $actuationBatch): int {
            $rx = (int) floor(microtime(true) * 1000);
            foreach ($sensorBatch as &$row) {
                $row['rx_ts_ms'] = $rx;
            }
            unset($row);

            DB::table('sensor_logs')->insert($sensorBatch);
            DB::table('actuation_logs')->insert($actuationBatch);

            return $rx;
        });

        if (!empty($physicalChecks)) {
            $physicalIds = array_unique(array_column($physicalChecks, 0));
            DB::table('nodes')->whereIn('id', $physicalIds)->update(['last_seen_at' => now()]);
            foreach ($physicalChecks as [$physNodeId, $sRow, $aRow]) {
                $this->alertEvaluator->evaluateTelemetry($physNodeId, $sRow, $aRow);
            }
        }

        return response()->json([
            'status' => 'ok',
            'persisted' => count($sensorBatch),
            'rx_ts_ms' => $rxMs,
        ], 201);
    }

    public function actuation(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'node_id' => ['required', 'string', 'max:64'],
            'actuator_type' => ['required', 'string', 'max:64'],
            'action_state' => ['required', 'string', 'max:32'],
            'duration' => ['nullable', 'integer', 'min:0'],
            'triggered_by' => ['required', 'in:AI_AUTO,SCHEDULED,MANUAL_OVERRIDE'],
            'ts' => ['nullable', 'numeric'],
            'run_tag' => ['nullable', 'string', 'max:64'],
        ]);

        $nodeId = $this->nodeResolver->resolveId($validated['node_id']);
        if ($nodeId === null) {
            return response()->json(['message' => 'Unknown or inactive node_id.'], 422);
        }

        $txTsMs = $this->normalizeTimestampMs($validated['ts'] ?? null);
        $recordedAt = $this->formatTimestampMs($txTsMs);

        $actuation = ActuationLog::create([
            'node_id' => $nodeId,
            'actuator_type' => $validated['actuator_type'],
            'action_state' => $validated['action_state'],
            'duration' => (int) ($validated['duration'] ?? 0),
            'triggered_by' => $validated['triggered_by'],
            'recorded_at' => $recordedAt,
            'run_tag' => $validated['run_tag'] ?? null,
        ]);

        if (empty($validated['run_tag']) && !str_starts_with($validated['node_id'], 'sim_')) {
            DB::table('nodes')->where('id', $nodeId)->update(['last_seen_at' => now()]);
            $this->alertEvaluator->evaluateEmptyReservoir($nodeId, $actuation->toArray());
        }

        return response()->json([
            'status' => 'ok',
            'actuation_id' => $actuation->id,
        ], 201);
    }

    public function status(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'node_id' => ['required', 'string', 'max:64'],
            'event' => ['nullable', 'string', 'max:64'],
            'status' => ['nullable', 'string', 'max:64'],
            'alert_type' => ['nullable', 'string', 'max:64'],
            'stage' => ['nullable'],
            'fault_flags' => ['nullable', 'array'],
            'recovered' => ['nullable', 'boolean'],
            'message' => ['nullable', 'string'],
            'action_required' => ['nullable', 'string'],
        ]);

        $node = Node::query()->where('node_code', $validated['node_id'])->first();
        if ($node === null) {
            return response()->json(['message' => 'Unknown node_id.'], 422);
        }

        $result = $this->alertEvaluator->handleStatusEvent($node, $request->all());

        return response()->json([
            'status' => 'ok',
            'node_id' => $node->node_code,
            'fault_opened' => $result['fault_opened'],
            'auto_resolved_count' => $result['auto_resolved_count'],
        ], 200);
    }

    private function normalizeTimestampMs(mixed $ts): int
    {
        if ($ts === null || !is_numeric($ts)) {
            return (int) floor(microtime(true) * 1000);
        }

        $raw = (int) $ts;
        if ($raw <= 0) {
            return (int) floor(microtime(true) * 1000);
        }

        return $raw < 1000000000000 ? ($raw * 1000) : $raw;
    }

    private function formatTimestampMs(int $ms): string
    {
        $sec = intdiv($ms, 1000);
        $rem = $ms % 1000;

        return date('Y-m-d H:i:s', $sec).sprintf('.%03d', $rem);
    }

    private function nullableFloat(mixed $value): ?float
    {
        return ($value === null || $value === '' || !is_numeric($value)) ? null : (float) $value;
    }
}
