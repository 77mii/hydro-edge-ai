<?php

namespace App\Http\Controllers;

use App\Models\ActuationLog;
use App\Models\Alert;
use App\Models\Node;
use App\Models\Role;
use App\Models\SensorLog;
use App\Models\User;
use Illuminate\Http\Request;
use Illuminate\View\View;

class DashboardController extends Controller
{
    public function index(Request $request): View
    {
        /** @var User $user */
        $user = $request->user();
        $user->loadMissing('role');

        if ($user->isGuest()) {
            return view('dashboard.pending-approval', ['user' => $user]);
        }

        $physicalNodes = Node::query()
            ->physical()
            ->with(['thresholdConfigs', 'scheduleConfigs'])
            ->orderBy('node_code')
            ->get();

        $selectedNode = $physicalNodes->first();

        if ($user->isAdmin()) {
            $users = User::query()->with('role')->orderBy('id')->get();
            $roles = Role::query()->orderBy('id')->get();
            $totalPhysicalNodes = $physicalNodes->count();
            $onlinePhysicalNodes = $physicalNodes->filter(
                fn (Node $n): bool => $n->last_seen_at !== null && $n->last_seen_at->gt(now()->subMinutes(5))
            )->count();
            $virtualNodesCount = Node::query()->where('node_code', 'like', 'sim_%')->count();
            $openAlertsCount = Alert::query()->open()->count();
            $recentLogs = SensorLog::query()->with('node')->orderByDesc('id')->limit(15)->get();
            $recentActuations = ActuationLog::query()->with('node')->orderByDesc('id')->limit(15)->get();
            $alerts = Alert::query()->with(['node', 'acknowledger'])->orderByDesc('id')->limit(20)->get();

            return view('dashboard.admin', compact(
                'user',
                'users',
                'roles',
                'physicalNodes',
                'totalPhysicalNodes',
                'onlinePhysicalNodes',
                'virtualNodesCount',
                'openAlertsCount',
                'recentLogs',
                'recentActuations',
                'alerts'
            ));
        }

        if ($user->isAgronomist()) {
            $recentLogs = SensorLog::query()->with('node')->orderByDesc('id')->limit(20)->get();
            $recentActuations = ActuationLog::query()->with('node')->orderByDesc('id')->limit(20)->get();
            $alerts = Alert::query()->with(['node', 'acknowledger'])->orderByDesc('id')->limit(20)->get();

            return view('dashboard.agronomist', compact(
                'user',
                'physicalNodes',
                'selectedNode',
                'recentLogs',
                'recentActuations',
                'alerts'
            ));
        }

        // Operator Dashboard: Logistics Kanban + Maintenance Mode
        $unacknowledgedAlerts = Alert::query()
            ->with('node')
            ->where('status', Alert::STATUS_UNACKNOWLEDGED)
            ->orderByDesc('id')
            ->get();
        $acknowledgedAlerts = Alert::query()
            ->with(['node', 'acknowledger'])
            ->where('status', Alert::STATUS_ACKNOWLEDGED)
            ->orderByDesc('id')
            ->get();
        $resolvedAlerts = Alert::query()
            ->with(['node', 'acknowledger'])
            ->whereIn('status', [Alert::STATUS_RESOLVED, Alert::STATUS_AUTO_RESOLVED])
            ->orderByDesc('id')
            ->limit(20)
            ->get();
        $recentLogs = SensorLog::query()->with('node')->orderByDesc('id')->limit(15)->get();

        return view('dashboard.operator', compact(
            'user',
            'physicalNodes',
            'selectedNode',
            'unacknowledgedAlerts',
            'acknowledgedAlerts',
            'resolvedAlerts',
            'recentLogs'
        ));
    }
}
