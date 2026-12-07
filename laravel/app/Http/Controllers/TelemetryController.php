<?php

namespace App\Http\Controllers;

use App\Models\ActuationLog;
use App\Models\Alert;
use App\Models\Node;
use App\Models\ScheduleConfig;
use App\Models\SensorLog;
use App\Models\ThresholdConfig;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Gate;
use Symfony\Component\HttpFoundation\StreamedResponse;

class TelemetryController extends Controller
{
    public function live(Request $request): JsonResponse
    {
        Gate::authorize('view-live-telemetry');

        $nodeCode = $request->query('node_code', 'node_01');
        $limit = min(max((int) $request->query('limit', 30), 1), 200);

        $node = Node::query()->where('node_code', $nodeCode)->first();
        if ($node === null) {
            return response()->json(['node' => null, 'logs' => []]);
        }

        $logs = SensorLog::query()
            ->where('node_id', $node->id)
            ->whereNull('run_tag')
            ->orderByDesc('id')
            ->limit($limit)
            ->get()
            ->reverse()
            ->values();

        return response()->json([
            'node' => $node,
            'logs' => $logs,
        ]);
    }

    public function exportCsv(Request $request): StreamedResponse
    {
        Gate::authorize('export-sensor-logs');

        $nodeCode = $request->query('node_code');

        return response()->streamDownload(function () use ($nodeCode): void {
            $handle = fopen('php://output', 'w');
            fputcsv($handle, [
                'id',
                'node_code',
                'pH',
                'tds',
                'water_temp',
                'air_temp',
                'humidity',
                'recorded_at',
                'tx_ts_ms',
                'rx_ts_ms',
                'nodered_delay_ms',
                'run_tag',
            ]);

            $query = SensorLog::query()
                ->join('nodes', 'nodes.id', '=', 'sensor_logs.node_id')
                ->select('sensor_logs.*', 'nodes.node_code')
                ->orderByDesc('sensor_logs.id')
                ->limit(5000);

            if ($nodeCode) {
                $query->where('nodes.node_code', $nodeCode);
            }

            foreach ($query->cursor() as $row) {
                fputcsv($handle, [
                    $row->id,
                    $row->node_code,
                    $row->pH,
                    $row->tds,
                    $row->water_temp,
                    $row->air_temp,
                    $row->humidity,
                    $row->recorded_at,
                    $row->tx_ts_ms,
                    $row->rx_ts_ms,
                    $row->nodered_delay_ms,
                    $row->run_tag,
                ]);
            }

            fclose($handle);
        }, 'sensor_logs_export.csv', [
            'Content-Type' => 'text/csv; charset=UTF-8',
        ]);
    }

    public function configs(): JsonResponse
    {
        Gate::authorize('view-configs');

        return response()->json([
            'thresholds' => ThresholdConfig::query()->with(['node', 'updater'])->get(),
            'schedules' => ScheduleConfig::query()->with(['node', 'updater'])->get(),
        ]);
    }

    public function actuations(): JsonResponse
    {
        Gate::authorize('view-actuation-logs');

        $logs = ActuationLog::query()
            ->with('node')
            ->whereNull('run_tag')
            ->orderByDesc('id')
            ->limit(100)
            ->get();

        return response()->json(['actuation_logs' => $logs]);
    }

    public function alerts(): JsonResponse
    {
        $this->authorize('viewAny', Alert::class);

        $alerts = Alert::query()
            ->with(['node', 'acknowledger'])
            ->orderByDesc('id')
            ->limit(100)
            ->get();

        return response()->json(['alerts' => $alerts]);
    }
}
