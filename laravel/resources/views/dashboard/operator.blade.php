@extends('layouts.app')

@section('title', 'Operator Logistics Kanban — Hydro-Edge-AI')

@section('content')
<div class="mb-6 flex flex-wrap items-center justify-between gap-4">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Operator Physical Logistics Kanban &amp; Maintenance</h1>
        <p class="text-sm text-slate-500">Panel 3 &middot; Two-Step Alert Resolution State Machine &amp; Node Maintenance Mode</p>
    </div>
</div>

<!-- Node Maintenance Mode Controls -->
<section class="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
    <h2 class="mb-3 text-base font-bold text-slate-900">Per-Node Maintenance Mode (Pause Edge-AI Dosing)</h2>
    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        @foreach ($physicalNodes as $node)
            <div class="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                <div>
                    <div class="font-mono text-sm font-bold text-slate-900">{{ $node->node_code }}</div>
                    <div class="text-xs text-slate-500">{{ $node->name }}</div>
                </div>
                <form method="POST" action="{{ route('nodes.maintenance', $node) }}">
                    @csrf
                    @method('PATCH')
                    <input type="hidden" name="maintenance_mode" value="{{ $node->maintenance_mode ? '0' : '1' }}">
                    <button type="submit"
                        class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white {{ $node->maintenance_mode ? 'bg-amber-600 hover:bg-amber-700' : 'bg-emerald-600 hover:bg-emerald-700' }}">
                        {{ $node->maintenance_mode ? 'Maintenance ON (Disable)' : 'Normal Mode (Enable Maint.)' }}
                    </button>
                </form>
            </div>
        @endforeach
    </div>
</section>

<!-- 3-Column Logistics Kanban Board -->
<div class="grid grid-cols-1 gap-5 lg:grid-cols-3">
    <!-- Column 1: Unacknowledged -->
    <section class="rounded-xl border border-rose-200 bg-white p-4 shadow-sm">
        <div class="mb-3 flex items-center justify-between border-b border-rose-100 pb-2">
            <h3 class="text-sm font-bold text-rose-800">Unacknowledged</h3>
            <span class="rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-bold text-rose-700">{{ $unacknowledgedAlerts->count() }}</span>
        </div>
        <div class="space-y-3">
            @forelse ($unacknowledgedAlerts as $alert)
                <div class="rounded-lg border border-rose-200 bg-rose-50/40 p-3 text-xs">
                    <div class="flex items-center justify-between">
                        <span class="font-mono font-bold text-slate-900">{{ $alert->node?->node_code }} &middot; {{ $alert->alert_type }}</span>
                        <span class="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-rose-800">{{ $alert->severity }}</span>
                    </div>
                    <p class="mt-1.5 text-slate-700">{{ $alert->message }}</p>
                    @if ($alert->action_required)
                        <p class="mt-1 rounded bg-white px-2 py-1 font-medium text-slate-800">Action: {{ $alert->action_required }}</p>
                    @endif
                    <div class="mt-3 flex items-center gap-2">
                        <form method="POST" action="{{ route('alerts.acknowledge', $alert) }}">
                            @csrf
                            @method('PATCH')
                            <button type="submit" class="rounded bg-amber-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-amber-700">
                                Acknowledge
                            </button>
                        </form>
                        <button type="button" disabled title="Acknowledge alert first before resolving"
                            class="cursor-not-allowed rounded border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-400">
                            Resolve (Locked)
                        </button>
                    </div>
                </div>
            @empty
                <div class="py-6 text-center text-xs text-slate-400">No unacknowledged alerts.</div>
            @endforelse
        </div>
    </section>

    <!-- Column 2: Acknowledged -->
    <section class="rounded-xl border border-amber-200 bg-white p-4 shadow-sm">
        <div class="mb-3 flex items-center justify-between border-b border-amber-100 pb-2">
            <h3 class="text-sm font-bold text-amber-800">Acknowledged (In Progress)</h3>
            <span class="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-800">{{ $acknowledgedAlerts->count() }}</span>
        </div>
        <div class="space-y-3">
            @forelse ($acknowledgedAlerts as $alert)
                <div class="rounded-lg border border-amber-200 bg-amber-50/40 p-3 text-xs">
                    <div class="flex items-center justify-between">
                        <span class="font-mono font-bold text-slate-900">{{ $alert->node?->node_code }} &middot; {{ $alert->alert_type }}</span>
                        <span class="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-800">{{ $alert->severity }}</span>
                    </div>
                    <p class="mt-1.5 text-slate-700">{{ $alert->message }}</p>
                    @if ($alert->action_required)
                        <p class="mt-1 rounded bg-white px-2 py-1 font-medium text-slate-800">Action: {{ $alert->action_required }}</p>
                    @endif
                    <div class="mt-1.5 text-[11px] text-slate-500">
                        Ack by {{ $alert->acknowledger?->name ?? 'Operator' }} &middot; {{ $alert->acknowledged_at?->diffForHumans() }}
                    </div>
                    <div class="mt-3">
                        <form method="POST" action="{{ route('alerts.resolve', $alert) }}">
                            @csrf
                            @method('PATCH')
                            <button type="submit" class="rounded bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-700">
                                Mark Resolved
                            </button>
                        </form>
                    </div>
                </div>
            @empty
                <div class="py-6 text-center text-xs text-slate-400">No acknowledged alerts in progress.</div>
            @endforelse
        </div>
    </section>

    <!-- Column 3: Resolved & AUTO_RESOLVED -->
    <section class="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm">
        <div class="mb-3 flex items-center justify-between border-b border-emerald-100 pb-2">
            <h3 class="text-sm font-bold text-emerald-800">Resolved &amp; AUTO_RESOLVED</h3>
            <span class="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">{{ $resolvedAlerts->count() }}</span>
        </div>
        <div class="space-y-3">
            @forelse ($resolvedAlerts as $alert)
                <div class="rounded-lg border border-emerald-200 bg-emerald-50/30 p-3 text-xs">
                    <div class="flex items-center justify-between">
                        <span class="font-mono font-bold text-slate-900">{{ $alert->node?->node_code }} &middot; {{ $alert->alert_type }}</span>
                        <span class="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-emerald-800">{{ $alert->status }}</span>
                    </div>
                    <p class="mt-1.5 text-slate-700">{{ $alert->message }}</p>
                    <div class="mt-1.5 text-[11px] text-slate-500">
                        Closed {{ $alert->resolved_at?->diffForHumans() ?? $alert->updated_at?->diffForHumans() }}
                    </div>
                </div>
            @empty
                <div class="py-6 text-center text-xs text-slate-400">No resolved alerts yet.</div>
            @endforelse
        </div>
    </section>
</div>

<!-- Live Telemetry Read-Only Snapshot -->
<section class="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
    <h2 class="mb-3 text-base font-bold text-slate-900">Live Field Telemetry (Read-Only)</h2>
    <div class="h-48">
        <canvas id="operatorChart"></canvas>
    </div>
</section>
@endsection

@push('scripts')
<script>
const opCtx = document.getElementById('operatorChart');
if (opCtx) {
    const opChart = new Chart(opCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                { label: 'pH', data: [], borderColor: '#059669', tension: 0.25 },
                { label: 'Water Temp (°C)', data: [], borderColor: '#2563eb', tension: 0.25 }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });

    async function refreshOpLive() {
        try {
            const res = await fetch('{{ route("telemetry.live", ["node_code" => $selectedNode?->node_code ?? "node_01", "limit" => 20]) }}');
            if (!res.ok) return;
            const data = await res.json();
            const logs = data.logs || [];
            opChart.data.labels = logs.map(l => (l.recorded_at || '').slice(11, 19));
            opChart.data.datasets[0].data = logs.map(l => l.pH);
            opChart.data.datasets[1].data = logs.map(l => l.water_temp);
            opChart.update();
        } catch (_) {}
    }
    refreshOpLive();
    setInterval(refreshOpLive, 5000);
}
</script>
@endpush
