@extends('layouts.app')

@section('title', 'Administrator Control Center — Hydro-Edge-AI')

@section('content')
<div class="mb-6 flex flex-wrap items-center justify-between gap-4">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Administrator Control Center</h1>
        <p class="text-sm text-slate-500">Panel 1 &middot; System Governance, User Role Elevation, Node Registry & Read-Only Telemetry Audit</p>
    </div>
    <div class="flex items-center gap-3">
        <a href="{{ route('telemetry.export') }}" class="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100">
            Export Sensor Logs (CSV)
        </a>
    </div>
</div>

<!-- Executive KPIs -->
<div class="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
    <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div class="text-xs font-semibold uppercase tracking-wide text-slate-500">Physical Nodes Online</div>
        <div class="mt-2 text-2xl font-bold text-slate-900">{{ $onlinePhysicalNodes }} / {{ $totalPhysicalNodes }}</div>
        <div class="mt-1 text-xs text-slate-500">Heartbeat within 5 min</div>
    </div>
    <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div class="text-xs font-semibold uppercase tracking-wide text-slate-500">Virtual Benchmark Nodes</div>
        <div class="mt-2 text-2xl font-bold text-slate-900">{{ $virtualNodesCount }}</div>
        <div class="mt-1 text-xs text-slate-500">FK-ready Locust pool</div>
    </div>
    <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div class="text-xs font-semibold uppercase tracking-wide text-slate-500">Registered Accounts</div>
        <div class="mt-2 text-2xl font-bold text-slate-900">{{ $users->count() }}</div>
        <div class="mt-1 text-xs text-slate-500">RBAC managed accounts</div>
    </div>
    <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div class="text-xs font-semibold uppercase tracking-wide text-slate-500">Open Logistics Alerts</div>
        <div class="mt-2 text-2xl font-bold {{ $openAlertsCount > 0 ? 'text-rose-600' : 'text-emerald-600' }}">{{ $openAlertsCount }}</div>
        <div class="mt-1 text-xs text-slate-500">Read-only (Operator owned)</div>
    </div>
</div>

<div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
    <!-- User Role Elevation CRUD -->
    <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 class="text-base font-bold text-slate-900">User Accounts &amp; Role Assignment</h2>
        <p class="mb-4 text-xs text-slate-500">Elevate unverified guests or assign operational roles.</p>

        <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-slate-200 text-xs">
                <thead class="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                        <th class="px-3 py-2">User</th>
                        <th class="px-3 py-2">Current Role</th>
                        <th class="px-3 py-2">Assign Role</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    @foreach ($users as $account)
                        <tr>
                            <td class="px-3 py-2">
                                <div class="font-semibold text-slate-800">{{ $account->name }}</div>
                                <div class="text-slate-500">{{ $account->email }}</div>
                            </td>
                            <td class="px-3 py-2 font-mono text-slate-700">{{ $account->role?->name }}</td>
                            <td class="px-3 py-2">
                                <form method="POST" action="{{ route('admin.users.role', $account) }}" class="flex items-center gap-2">
                                    @csrf
                                    @method('PATCH')
                                    <select name="role_id" class="rounded border border-slate-300 bg-white px-2 py-1 text-xs">
                                        @foreach ($roles as $role)
                                            <option value="{{ $role->id }}" @selected($account->role_id === $role->id)>
                                                {{ $role->display_name }}
                                            </option>
                                        @endforeach
                                    </select>
                                    <button type="submit" class="rounded bg-slate-800 px-2.5 py-1 text-xs font-semibold text-white hover:bg-slate-900">
                                        Save
                                    </button>
                                </form>
                            </td>
                        </tr>
                    @endforeach
                </tbody>
            </table>
        </div>
    </section>

    <!-- Physical Node Registry CRUD -->
    <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 class="text-base font-bold text-slate-900">Physical Node Registry</h2>
        <p class="mb-4 text-xs text-slate-500">Register ESP32 NFT nodes with default Pakcoy thresholds.</p>

        <form method="POST" action="{{ route('admin.nodes.store') }}" class="mb-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
            @csrf
            <input name="node_code" placeholder="node_02" required class="rounded-lg border border-slate-300 px-3 py-1.5 text-xs">
            <input name="name" placeholder="Indoor NFT Rack 2" required class="rounded-lg border border-slate-300 px-3 py-1.5 text-xs">
            <div class="flex gap-2">
                <input name="location" placeholder="Zone B" class="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs">
                <button type="submit" class="shrink-0 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700">
                    Add
                </button>
            </div>
        </form>

        <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-slate-200 text-xs">
                <thead class="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                        <th class="px-3 py-2">Code</th>
                        <th class="px-3 py-2">Name / Location</th>
                        <th class="px-3 py-2">Status</th>
                        <th class="px-3 py-2">Last Seen</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    @foreach ($physicalNodes as $node)
                        <tr>
                            <td class="px-3 py-2 font-mono font-semibold text-slate-800">{{ $node->node_code }}</td>
                            <td class="px-3 py-2">
                                <div class="font-medium text-slate-800">{{ $node->name }}</div>
                                <div class="text-slate-500">{{ $node->location ?? '—' }}</div>
                            </td>
                            <td class="px-3 py-2">
                                @if ($node->maintenance_mode)
                                    <span class="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-800">Maintenance</span>
                                @elseif ($node->is_active)
                                    <span class="rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">Active</span>
                                @else
                                    <span class="rounded-full bg-slate-200 px-2 py-0.5 font-semibold text-slate-700">Inactive</span>
                                @endif
                            </td>
                            <td class="px-3 py-2 text-slate-500">{{ $node->last_seen_at?->diffForHumans() ?? 'Never' }}</td>
                        </tr>
                    @endforeach
                </tbody>
            </table>
        </div>
    </section>
</div>

<!-- Read-Only Thresholds, Actuations & Alerts Audit -->
<div class="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
    <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div class="mb-3 flex items-center justify-between">
            <h2 class="text-base font-bold text-slate-900">Read-Only Agronomic Configs (node_01)</h2>
            <span class="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">Admin Read-Only</span>
        </div>
        @if ($physicalNodes->first())
            <table class="min-w-full divide-y divide-slate-200 text-xs">
                <thead class="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                        <th class="px-3 py-2">Parameter</th>
                        <th class="px-3 py-2">Min</th>
                        <th class="px-3 py-2">Target</th>
                        <th class="px-3 py-2">Max</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    @foreach ($physicalNodes->first()->thresholdConfigs as $cfg)
                        <tr>
                            <td class="px-3 py-2 font-mono font-semibold text-slate-800">{{ $cfg->param_type }}</td>
                            <td class="px-3 py-2">{{ $cfg->min_value }}</td>
                            <td class="px-3 py-2 font-semibold text-emerald-700">{{ $cfg->target_value }}</td>
                            <td class="px-3 py-2">{{ $cfg->max_value }}</td>
                        </tr>
                    @endforeach
                </tbody>
            </table>
        @endif
    </section>

    <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div class="mb-3 flex items-center justify-between">
            <h2 class="text-base font-bold text-slate-900">Read-Only Actuation &amp; Alert Audit</h2>
            <span class="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">Admin Read-Only</span>
        </div>
        <div class="max-h-56 overflow-y-auto">
            <table class="min-w-full divide-y divide-slate-200 text-xs">
                <thead class="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                        <th class="px-3 py-2">Node</th>
                        <th class="px-3 py-2">Type / Severity</th>
                        <th class="px-3 py-2">Status</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    @forelse ($alerts as $alert)
                        <tr>
                            <td class="px-3 py-2 font-mono">{{ $alert->node?->node_code }}</td>
                            <td class="px-3 py-2">
                                <span class="font-semibold">{{ $alert->alert_type }}</span>
                                <span class="text-slate-500">({{ $alert->severity }})</span>
                            </td>
                            <td class="px-3 py-2 font-semibold">{{ $alert->status }}</td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="3" class="px-3 py-4 text-center text-slate-400">No alerts recorded.</td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>
    </section>
</div>
@endsection
