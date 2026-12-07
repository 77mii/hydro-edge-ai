<?php

namespace App\Http\Controllers;

use App\Models\Alert;
use App\Models\Node;
use App\Services\AlertService;
use App\Services\DownlinkService;
use DomainException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class OperatorController extends Controller
{
    public function __construct(
        private readonly AlertService $alertService,
        private readonly DownlinkService $downlink,
    ) {}

    public function acknowledgeAlert(Request $request, Alert $alert): JsonResponse|RedirectResponse
    {
        $this->authorize('acknowledge', $alert);

        try {
            $updated = $this->alertService->acknowledge($alert, $request->user());
        } catch (DomainException $e) {
            return response()->json([
                'message' => $e->getMessage(),
                'status' => $alert->status,
            ], 422);
        }

        if ($request->expectsJson()) {
            return response()->json(['alert' => $updated]);
        }

        return back()->with('status', "Alert #{$updated->id} acknowledged.");
    }

    public function resolveAlert(Request $request, Alert $alert): JsonResponse|RedirectResponse
    {
        $this->authorize('resolve', $alert);

        try {
            $updated = $this->alertService->resolve($alert, $request->user());
        } catch (DomainException $e) {
            return response()->json([
                'message' => $e->getMessage(),
                'status' => $alert->status,
            ], 422);
        }

        if ($request->expectsJson()) {
            return response()->json(['alert' => $updated]);
        }

        return back()->with('status', "Alert #{$updated->id} resolved.");
    }

    public function toggleMaintenance(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('toggleMaintenance', $node);

        $newMode = $request->has('maintenance_mode')
            ? $request->boolean('maintenance_mode')
            : !$node->maintenance_mode;

        $node->update(['maintenance_mode' => $newMode]);

        $dispatch = $this->downlink->dispatch($node->node_code, 'mode', [
            'maintenance_mode' => $newMode,
        ]);

        if ($request->expectsJson()) {
            return response()->json([
                'node' => $node->fresh(),
                'downlink' => $dispatch,
            ]);
        }

        $label = $newMode ? 'ENABLED' : 'DISABLED';

        return back()->with('status', "Maintenance Mode {$label} for {$node->node_code}.");
    }
}
