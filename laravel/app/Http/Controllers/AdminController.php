<?php

namespace App\Http\Controllers;

use App\Models\Alert;
use App\Models\Node;
use App\Models\Role;
use App\Models\ScheduleConfig;
use App\Models\SensorLog;
use App\Models\ThresholdConfig;
use App\Models\User;
use App\Services\NodeResolverService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\Hash;

class AdminController extends Controller
{
    public function kpis(Request $request): JsonResponse
    {
        Gate::authorize('view-admin-kpis');

        $physicalNodes = Node::query()->physical()->get();
        $onlineCount = $physicalNodes->filter(
            fn (Node $n): bool => $n->last_seen_at !== null && $n->last_seen_at->gt(now()->subMinutes(5))
        )->count();

        return response()->json([
            'physical_nodes_total' => $physicalNodes->count(),
            'physical_nodes_online' => $onlineCount,
            'virtual_nodes_total' => Node::query()->where('node_code', 'like', 'sim_%')->count(),
            'users_total' => User::query()->count(),
            'open_alerts_count' => Alert::query()->open()->count(),
            'sensor_logs_total' => SensorLog::query()->count(),
        ]);
    }

    public function usersIndex(): JsonResponse
    {
        $this->authorize('viewAny', User::class);

        $users = User::query()->with('role')->orderBy('id')->get();

        return response()->json(['users' => $users]);
    }

    public function storeUser(Request $request): JsonResponse|RedirectResponse
    {
        $this->authorize('create', User::class);

        $validated = $request->validate([
            'name' => ['required', 'string', 'max:255'],
            'email' => ['required', 'email', 'max:255', 'unique:users,email'],
            'password' => ['required', 'string', 'min:8'],
            'role_id' => ['required', 'exists:roles,id'],
        ]);

        $user = User::create([
            'name' => $validated['name'],
            'email' => $validated['email'],
            'password' => Hash::make($validated['password']),
            'role_id' => $validated['role_id'],
            'email_verified_at' => now(),
        ]);

        if ($request->expectsJson()) {
            return response()->json(['user' => $user->load('role')], 201);
        }

        return back()->with('status', "User {$user->email} created.");
    }

    public function updateUserRole(Request $request, User $user): JsonResponse|RedirectResponse
    {
        $this->authorize('updateRole', User::class);

        $validated = $request->validate([
            'role_id' => ['sometimes', 'exists:roles,id'],
            'role_name' => ['sometimes', 'exists:roles,name'],
        ]);

        if (isset($validated['role_name'])) {
            $role = Role::query()->where('name', $validated['role_name'])->firstOrFail();
            $roleId = $role->id;
        } elseif (isset($validated['role_id'])) {
            $roleId = (int) $validated['role_id'];
        } else {
            return response()->json(['message' => 'Either role_id or role_name is required.'], 422);
        }

        $user->update(['role_id' => $roleId]);

        if ($request->expectsJson()) {
            return response()->json(['user' => $user->fresh('role')]);
        }

        return back()->with('status', "Updated role for {$user->email}.");
    }

    public function destroyUser(Request $request, User $user): JsonResponse|RedirectResponse
    {
        $this->authorize('delete', $user);

        $user->delete();

        if ($request->expectsJson()) {
            return response()->json(['deleted' => true]);
        }

        return back()->with('status', 'User deleted.');
    }

    public function nodesIndex(): JsonResponse
    {
        $this->authorize('create', Node::class);

        $nodes = Node::query()->physical()->orderBy('node_code')->get();

        return response()->json(['nodes' => $nodes]);
    }

    public function storeNode(Request $request): JsonResponse|RedirectResponse
    {
        $this->authorize('create', Node::class);

        $validated = $request->validate([
            'node_code' => ['required', 'string', 'max:64', 'unique:nodes,node_code'],
            'name' => ['required', 'string', 'max:255'],
            'location' => ['nullable', 'string', 'max:255'],
            'is_active' => ['sometimes', 'boolean'],
        ]);

        $node = Node::create([
            'node_code' => $validated['node_code'],
            'name' => $validated['name'],
            'location' => $validated['location'] ?? null,
            'is_active' => $request->boolean('is_active', true),
            'maintenance_mode' => false,
        ]);

        if (!str_starts_with($node->node_code, 'sim_')) {
            foreach (ThresholdConfig::defaultPakcoyThresholds() as $threshold) {
                ThresholdConfig::create([
                    'node_id' => $node->id,
                    'param_type' => $threshold['param_type'],
                    'min_value' => $threshold['min_value'],
                    'max_value' => $threshold['max_value'],
                    'target_value' => $threshold['target_value'],
                    'updated_by' => $request->user()?->id,
                ]);
            }

            ScheduleConfig::create([
                'node_id' => $node->id,
                'actuator_type' => 'GROW_LIGHT',
                'time_on' => '06:00:00',
                'time_off' => '18:00:00',
                'updated_by' => $request->user()?->id,
            ]);
        }

        NodeResolverService::clearCache();

        if ($request->expectsJson()) {
            return response()->json(['node' => $node], 201);
        }

        return back()->with('status', "Node {$node->node_code} registered.");
    }

    public function updateNode(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('update', $node);

        $validated = $request->validate([
            'name' => ['required', 'string', 'max:255'],
            'location' => ['nullable', 'string', 'max:255'],
            'is_active' => ['sometimes', 'boolean'],
        ]);

        $node->update([
            'name' => $validated['name'],
            'location' => $validated['location'] ?? $node->location,
            'is_active' => $request->has('is_active') ? $request->boolean('is_active') : $node->is_active,
        ]);

        NodeResolverService::clearCache();

        if ($request->expectsJson()) {
            return response()->json(['node' => $node->fresh()]);
        }

        return back()->with('status', "Node {$node->node_code} updated.");
    }

    public function destroyNode(Request $request, Node $node): JsonResponse|RedirectResponse
    {
        $this->authorize('delete', $node);

        $node->delete();
        NodeResolverService::clearCache();

        if ($request->expectsJson()) {
            return response()->json(['deleted' => true]);
        }

        return back()->with('status', 'Node deleted.');
    }
}
