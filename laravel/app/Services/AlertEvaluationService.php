<?php

namespace App\Services;

use App\Models\ActuationLog;
use App\Models\Alert;
use App\Models\Node;
use App\Models\SensorLog;
use App\Models\ThresholdConfig;
use Illuminate\Support\Facades\DB;

/**
 * Sole owner of alert generation, empty-reservoir correlation, and Stage 3/4 fault lifecycle.
 */
class AlertEvaluationService
{
    private const EMPTY_RESERVOIR_MAP = [
        'PUMP_PH_DOWN' => [
            'alert_type' => 'PH_DOWN_EMPTY',
            'param' => 'pH',
            'min_delta' => 0.05,
            'message' => '3 consecutive AI_AUTO pH Down pulses produced negligible pH shift (< 0.05).',
            'action' => 'Refill pH Down container and verify peristaltic tubing',
        ],
        'PUMP_AB_MIX' => [
            'alert_type' => 'AB_MIX_EMPTY',
            'param' => 'tds',
            'min_delta' => 15.0,
            'message' => '3 consecutive AI_AUTO AB Mix pulses produced negligible TDS shift (< 15 ppm).',
            'action' => 'Refill AB Mix stock containers and verify peristaltic tubing',
        ],
        'PUMP_FRESHWATER' => [
            'alert_type' => 'FRESHWATER_EMPTY',
            'param' => 'tds',
            'min_delta' => 15.0,
            'message' => '3 consecutive AI_AUTO freshwater dilution pulses produced negligible TDS shift (< 15 ppm).',
            'action' => 'Refill freshwater reservoir and inspect dilution valve/tubing',
        ],
    ];

    public function openDeduplicated(
        int $nodeId,
        string $alertType,
        string $severity,
        string $message,
        ?string $actionRequired = null
    ): ?Alert {
        $exists = Alert::query()
            ->where('node_id', $nodeId)
            ->where('alert_type', $alertType)
            ->open()
            ->exists();

        if ($exists) {
            return null;
        }

        return Alert::create([
            'node_id' => $nodeId,
            'alert_type' => $alertType,
            'severity' => $severity,
            'message' => $message,
            'action_required' => $actionRequired,
            'status' => Alert::STATUS_UNACKNOWLEDGED,
        ]);
    }

    /**
     * Evaluate incoming physical telemetry against node thresholds and empty-reservoir correlation.
     *
     * @param  array<string, mixed>  $sensorData
     * @param  array<string, mixed>|null  $actuationData
     */
    public function evaluateTelemetry(int $nodeId, array $sensorData, ?array $actuationData = null): void
    {
        $configs = ThresholdConfig::query()
            ->where('node_id', $nodeId)
            ->get()
            ->keyBy('param_type');

        if ($configs->isNotEmpty()) {
            $waterTemp = $sensorData['water_temp'] ?? null;
            if ($waterTemp !== null && $configs->has('water_temp')) {
                $wtConfig = $configs->get('water_temp');
                $wt = (float) $waterTemp;
                if ($wt > $wtConfig->max_value) {
                    $this->openDeduplicated(
                        $nodeId,
                        'THERMAL_WARNING',
                        'warning',
                        sprintf('Water temperature %.2f °C exceeds safe max %.2f °C (AB Mix dosing inhibited).', $wt, $wtConfig->max_value),
                        'Inspect reservoir cooling/chiller; Edge AI AB Mix dosing is inhibited above max water temperature.'
                    );
                } elseif ($wt < $wtConfig->min_value) {
                    $this->openDeduplicated(
                        $nodeId,
                        'THRESHOLD_BREACH',
                        'warning',
                        sprintf('Water temperature %.2f °C dropped below min %.2f °C.', $wt, $wtConfig->min_value),
                        'Check reservoir heater/ambient insulation.'
                    );
                }
            }

            $breaches = [];
            foreach (['pH', 'tds', 'air_temp', 'humidity'] as $param) {
                $val = $sensorData[$param] ?? null;
                if ($val === null || !$configs->has($param)) {
                    continue;
                }
                $cfg = $configs->get($param);
                $num = (float) $val;
                if ($num < $cfg->min_value || $num > $cfg->max_value) {
                    $breaches[] = sprintf('%s=%.2f (allowed %.2f..%.2f)', $param, $num, $cfg->min_value, $cfg->max_value);
                }
            }

            if (!empty($breaches)) {
                $this->openDeduplicated(
                    $nodeId,
                    'THRESHOLD_BREACH',
                    'warning',
                    'Telemetry out of bounds: '.implode(', ', $breaches),
                    'Check nutrient solution balance, dosing pumps, and greenhouse climate.'
                );
            }
        }

        if ($actuationData !== null) {
            $this->evaluateEmptyReservoir($nodeId, $actuationData);
        }
    }

    /**
     * Detect 3 consecutive AI_AUTO dosing pulses with negligible sensor response.
     *
     * @param  array<string, mixed>  $actuationData
     */
    public function evaluateEmptyReservoir(int $nodeId, array $actuationData): void
    {
        $actuatorType = (string) ($actuationData['actuator_type'] ?? 'IDLE');
        $triggeredBy = (string) ($actuationData['triggered_by'] ?? '');
        $actionState = (string) ($actuationData['action_state'] ?? 'OFF');
        $duration = (int) ($actuationData['duration'] ?? 0);

        if (
            $triggeredBy !== ActuationLog::TRIGGER_AI_AUTO
            || !isset(self::EMPTY_RESERVOIR_MAP[$actuatorType])
            || ($actionState !== 'ON' && $duration <= 0)
        ) {
            return;
        }

        $pulses = ActuationLog::query()
            ->where('node_id', $nodeId)
            ->where('actuator_type', '!=', 'IDLE')
            ->where(function ($q): void {
                $q->where('action_state', 'ON')->orWhere('duration', '>', 0);
            })
            ->orderByDesc('id')
            ->limit(3)
            ->get();

        if ($pulses->count() < 3) {
            return;
        }

        $allMatch = $pulses->every(
            fn (ActuationLog $log): bool => $log->triggered_by === ActuationLog::TRIGGER_AI_AUTO
                && $log->actuator_type === $actuatorType
        );

        if (!$allMatch) {
            return;
        }

        $oldestPulse = $pulses->last();
        $rule = self::EMPTY_RESERVOIR_MAP[$actuatorType];
        $param = $rule['param'];

        $firstSensor = SensorLog::query()
            ->where('node_id', $nodeId)
            ->whereNotNull($param)
            ->where('recorded_at', '<=', $oldestPulse->recorded_at)
            ->orderByDesc('recorded_at')
            ->orderByDesc('id')
            ->first();

        if ($firstSensor === null) {
            $firstSensor = SensorLog::query()
                ->where('node_id', $nodeId)
                ->whereNotNull($param)
                ->orderBy('recorded_at')
                ->orderBy('id')
                ->first();
        }

        $latestSensor = SensorLog::query()
            ->where('node_id', $nodeId)
            ->whereNotNull($param)
            ->orderByDesc('recorded_at')
            ->orderByDesc('id')
            ->first();

        if ($firstSensor === null || $latestSensor === null || $firstSensor->id === $latestSensor->id) {
            return;
        }

        $delta = abs((float) $latestSensor->{$param} - (float) $firstSensor->{$param});
        if ($delta < $rule['min_delta']) {
            $this->openDeduplicated(
                $nodeId,
                $rule['alert_type'],
                'critical',
                $rule['message'],
                $rule['action']
            );
        }
    }

    /**
     * Handle QoS 1 node status events (Stage 3 SENSOR_FAULT creation and Stage 4 AUTO_RESOLVED transition).
     *
     * @param  array<string, mixed>  $payload
     * @return array{fault_opened: bool, auto_resolved_count: int}
     */
    public function handleStatusEvent(Node $node, array $payload): array
    {
        $event = strtoupper((string) ($payload['event'] ?? $payload['status'] ?? $payload['alert_type'] ?? ''));
        $stage = strtoupper((string) ($payload['stage'] ?? ''));
        $faultFlags = $payload['fault_flags'] ?? [];

        if ($event !== 'OFFLINE') {
            $node->update(['last_seen_at' => now()]);
        }

        $isStage4Recovery = in_array($event, ['AUTO_RESOLVED', 'SENSOR_RECOVERED', 'RECOVERED', 'STAGE_4_RECOVERY', 'OK'], true)
            || in_array($stage, ['4', 'STAGE_4'], true)
            || (!empty($payload['recovered']) && $payload['recovered'] === true);

        $isStage3Fault = !$isStage4Recovery && (
            in_array($event, ['SENSOR_FAULT', 'FAULT', 'DEGRADED'], true)
            || in_array($stage, ['3', 'STAGE_3'], true)
            || (is_array($faultFlags) && count($faultFlags) > 0)
        );

        $faultOpened = false;
        $autoResolvedCount = 0;

        if ($isStage3Fault) {
            $flagSummary = is_array($faultFlags) && count($faultFlags) > 0
                ? ' Flags: '.implode(', ', $faultFlags).'.'
                : '';

            $created = $this->openDeduplicated(
                $node->id,
                'SENSOR_FAULT',
                'critical',
                (string) ($payload['message'] ?? 'Stage 3 sensor fault reported by edge node (fail-safe mode active).'.$flagSummary),
                (string) ($payload['action_required'] ?? 'Inspect DS18B20/pH/TDS sensor wiring; alert transitions to AUTO_RESOLVED on Stage 4 recovery.')
            );
            $faultOpened = $created !== null;
        }

        if ($isStage4Recovery) {
            $autoResolvedCount = DB::table('alerts')
                ->where('node_id', $node->id)
                ->where('alert_type', 'SENSOR_FAULT')
                ->whereIn('status', [Alert::STATUS_UNACKNOWLEDGED, Alert::STATUS_ACKNOWLEDGED])
                ->update([
                    'status' => Alert::STATUS_AUTO_RESOLVED,
                    'resolved_at' => now(),
                    'updated_at' => now(),
                ]);
        }

        return [
            'fault_opened' => $faultOpened,
            'auto_resolved_count' => $autoResolvedCount,
        ];
    }
}
