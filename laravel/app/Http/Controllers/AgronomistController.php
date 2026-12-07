<?php

namespace App\Http\Controllers;

use App\Models\ActuationLog;
use App\Models\Node;
use App\Models\ScheduleConfig;
use App\Models\ThresholdConfig;
use App\Services\DownlinkService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class AgronomistController extends Controller
{
    public function __construct(
        private readonly DownlinkService $downlink,
    ) {}

    public function updateThresholds(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('update', ThresholdConfig::class);

        $validated = $request->validate([
            'thresholds' => ['required', 'array', 'min:1'],
            'thresholds.*.param_type' => ['required', 'in:pH,tds,water_temp,air_temp,humidity'],
            'thresholds.*.min_value' => ['required', 'numeric'],
            'thresholds.*.max_value' => ['required', 'numeric'],
            'thresholds.*.target_value' => ['required', 'numeric'],
        ]);

        $userId = $request->user()->id;
        $downlinkPayload = [];

        foreach ($validated['thresholds'] as $item) {
            if ((float) $item['min_value'] > (float) $item['max_value']) {
                return response()->json([
                    'message' => "min_value cannot exceed max_value for {$item['param_type']}.",
                ], 422);
            }

            ThresholdConfig::updateOrCreate(
                [
                    'node_id' => $node->id,
                    'param_type' => $item['param_type'],
                ],
                [
                    'min_value' => $item['min_value'],
                    'max_value' => $item['max_value'],
                    'target_value' => $item['target_value'],
                    'updated_by' => $userId,
                ]
            );

            $downlinkPayload[$item['param_type']] = [
                'min' => (float) $item['min_value'],
                'max' => (float) $item['max_value'],
                'target' => (float) $item['target_value'],
            ];
        }

        $dispatch = $this->downlink->dispatch($node->node_code, 'thresholds', $downlinkPayload);

        if ($request->expectsJson()) {
            return response()->json([
                'status' => 'updated',
                'node_id' => $node->node_code,
                'downlink' => $dispatch,
            ]);
        }

        return back()->with('status', "Thresholds updated for {$node->node_code} and dispatched via MQTT QoS 1.");
    }

    public function updateSchedules(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('update', ScheduleConfig::class);

        $validated = $request->validate([
            'actuator_type' => ['required', 'string', 'max:64'],
            'time_on' => ['required', 'date_format:H:i:s'],
            'time_off' => ['required', 'date_format:H:i:s'],
        ]);

        $schedule = ScheduleConfig::updateOrCreate(
            [
                'node_id' => $node->id,
                'actuator_type' => $validated['actuator_type'],
            ],
            [
                'time_on' => $validated['time_on'],
                'time_off' => $validated['time_off'],
                'updated_by' => $request->user()->id,
            ]
        );

        $dispatch = $this->downlink->dispatch($node->node_code, 'schedule', [
            'actuator_type' => $schedule->actuator_type,
            'time_on' => $schedule->time_on,
            'time_off' => $schedule->time_off,
        ]);

        if ($request->expectsJson()) {
            return response()->json([
                'status' => 'updated',
                'schedule' => $schedule,
                'downlink' => $dispatch,
            ]);
        }

        return back()->with('status', "Schedule updated for {$node->node_code} ({$schedule->actuator_type}).");
    }

    public function triggerOverride(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('triggerOverride', $node);

        $validated = $request->validate([
            'actuator_type' => ['required', 'string', 'max:64'],
            'action_state' => ['required', 'in:ON,OFF'],
            'duration' => ['required', 'integer', 'min:0', 'max:3600'],
        ]);

        $nowMs = (int) floor(microtime(true) * 1000);
        $recordedAt = date('Y-m-d H:i:s', intdiv($nowMs, 1000)).sprintf('.%03d', $nowMs % 1000);

        $log = ActuationLog::create([
            'node_id' => $node->id,
            'actuator_type' => $validated['actuator_type'],
            'action_state' => $validated['action_state'],
            'duration' => (int) $validated['duration'],
            'triggered_by' => ActuationLog::TRIGGER_MANUAL_OVERRIDE,
            'recorded_at' => $recordedAt,
        ]);

        $dispatch = $this->downlink->dispatch($node->node_code, 'override', [
            'actuator_type' => $validated['actuator_type'],
            'action_state' => $validated['action_state'],
            'duration' => (int) $validated['duration'],
            'triggered_by' => ActuationLog::TRIGGER_MANUAL_OVERRIDE,
            'ts' => $nowMs,
        ]);

        if ($request->expectsJson()) {
            return response()->json([
                'status' => 'dispatched',
                'actuation_log' => $log,
                'downlink' => $dispatch,
            ], 201);
        }

        return back()->with('status', "MANUAL_OVERRIDE ({$validated['actuator_type']} {$validated['action_state']}) sent to {$node->node_code}.");
    }
}
