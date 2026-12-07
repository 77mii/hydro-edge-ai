@extends('layouts.app')

@section('title', 'Agronomist Console — Hydro-Edge-AI')

@section('content')
<div class="mb-6 flex flex-wrap items-center justify-between gap-4">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Agronomist Threshold, Schedule &amp; Override Console</h1>
        <p class="text-sm text-slate-500">Panel 2 &middot; Pakcoy Setpoints, Photoperiod Schedules, Emergency Overrides &amp; Telemetry Audit</p>
    </div>
    <a href="{{ route('telemetry.export') }}" class="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100">
        Export Sensor Logs (CSV)
    </a>
</div>

@if ($selectedNode)
<!-- Live Telemetry Chart -->
<div class="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
    <div class="mb-3 flex items-center justify-between">
        <div>
            <h2 class="text-base font-bold text-slate-900">Live NFT Telemetry Stream ({{ $selectedNode->node_code }})</h2>
            <p class="text-xs text-slate-500">Polls <code>/telemetry/live</code> every 5 seconds for real-time pH, Water Temp, and TDS</p>
        </div>
        <span class="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">Pakcoy Vegetative Profile</span>
    </div>
    <div class="h-60">
        <canvas id="agronomistChart"></canvas>
    </div>
</div>

<div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
    <!-- Threshold Config Editor -->
    <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
        <h2 class="text-base font-bold text-slate-900">Pakcoy Threshold Configurations ({{ $selectedNode->node_code }})</h2>
        <p class="mb-4 text-xs text-slate-500">Saves to MySQL and pushes MQTT QoS 1 downlink via Node-RED.</p>

        <form method="POST" action="{{ route('nodes.thresholds.update', $selectedNode) }}" class="space-y-3">
            @csrf
            @method('PUT')
            <div class="overflow-x-auto">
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
                        @foreach ($selectedNode->thresholdConfigs as $idx => $cfg)
                            <tr>
                                <td class="px-3 py-2 font-mono font-semibold text-slate-800">
                                    {{ $cfg->param_type }}
                                    <input type="hidden" name="thresholds[{{ $idx }}][param_type]" value="{{ $cfg->param_type }}">
                                </td>
                                <td class="px-3 py-2">
                                    <input type="number" step="0.01" name="thresholds[{{ $idx }}][min_value]" value="{{ $cfg->min_value }}"
                                        class="w-24 rounded border border-slate-300 px-2 py-1 text-xs">
                                </td>
                                <td class="px-3 py-2">
                                    <input type="number" step="0.01" name="thresholds[{{ $idx }}][target_value]" value="{{ $cfg->target_value }}"
                                        class="w-24 rounded border border-slate-300 px-2 py-1 text-xs font-semibold text-emerald-700">
                                </td>
                                <td class="px-3 py-2">
                                    <input type="number" step="0.01" name="thresholds[{{ $idx }}][max_value]" value="{{ $cfg->max_value }}"
                                        class="w-24 rounded border border-slate-300 px-2 py-1 text-xs">
                                </td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
            <button type="submit" class="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700">
                Save &amp; Dispatch Thresholds
            </button>
        </form>
    </section>

    <!-- Schedule + Emergency Manual Override -->
    <div class="space-y-6">
        <section class="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 class="text-base font-bold text-slate-900">Photoperiod Schedule</h2>
            <p class="mb-3 text-xs text-slate-500">Grow light ON/OFF window (WIB).</p>
            @php $growSchedule = $selectedNode->scheduleConfigs->firstWhere('actuator_type', 'GROW_LIGHT'); @endphp
            <form method="POST" action="{{ route('nodes.schedules.update', $selectedNode) }}" class="space-y-3 text-xs">
                @csrf
                @method('PUT')
                <input type="hidden" name="actuator_type" value="GROW_LIGHT">
                <div>
                    <label class="block font-semibold text-slate-600">Time ON (HH:MM:SS)</label>
                    <input name="time_on" value="{{ $growSchedule?->time_on ?? '06:00:00' }}" required
                        class="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono">
                </div>
                <div>
                    <label class="block font-semibold text-slate-600">Time OFF (HH:MM:SS)</label>
                    <input name="time_off" value="{{ $growSchedule?->time_off ?? '18:00:00' }}" required
                        class="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono">
                </div>
                <button type="submit" class="w-full rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-900">
                    Update Schedule
                </button>
            </form>
        </section>

        <section class="rounded-xl border border-rose-200 bg-white p-5 shadow-sm">
            <h2 class="text-base font-bold text-rose-700">Emergency MANUAL_OVERRIDE</h2>
            <p class="mb-3 text-xs text-slate-500">Dispatches immediate QoS 1 command &amp; logs audit entry.</p>
            <form method="POST" action="{{ route('nodes.override', $selectedNode) }}" class="space-y-3 text-xs">
                @csrf
                <div>
                    <label class="block font-semibold text-slate-600">Actuator</label>
                    <select name="actuator_type" class="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5">
                        <option value="PUMP_PH_DOWN">PUMP_PH_DOWN</option>
                        <option value="PUMP_AB_MIX">PUMP_AB_MIX</option>
                        <option value="PUMP_FRESHWATER">PUMP_FRESHWATER</option>
                        <option value="GROW_LIGHT">GROW_LIGHT</option>
                    </select>
                </div>
                <div class="grid grid-cols-2 gap-2">
                    <div>
                        <label class="block font-semibold text-slate-600">State</label>
                        <select name="action_state" class="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5">
                            <option value="ON">ON</option>
                            <option value="OFF">OFF</option>
                        </select>
                    </div>
                    <div>
                        <label class="block font-semibold text-slate-600">Duration (s)</label>
                        <input type="number" name="duration" value="5" min="0" max="3600"
                            class="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5">
                    </div>
                </div>
                <button type="submit" class="w-full rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-700">
                    Dispatch Manual Override
                </button>
            </form>
        </section>
    </div>
</div>

<!-- Actuation Logs Audit -->
<section class="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
    <h2 class="mb-3 text-base font-bold text-slate-900">Recent Actuation Audit Trail</h2>
    <div class="overflow-x-auto">
        <table class="min-w-full divide-y divide-slate-200 text-xs">
            <thead class="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                    <th class="px-3 py-2">Node</th>
                    <th class="px-3 py-2">Actuator</th>
                    <th class="px-3 py-2">State</th>
                    <th class="px-3 py-2">Duration (s)</th>
                    <th class="px-3 py-2">Triggered By</th>
                    <th class="px-3 py-2">Recorded At</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
                @forelse ($recentActuations as $act)
                    <tr>
                        <td class="px-3 py-2 font-mono">{{ $act->node?->node_code }}</td>
                        <td class="px-3 py-2 font-semibold">{{ $act->actuator_type }}</td>
                        <td class="px-3 py-2">{{ $act->action_state }}</td>
                        <td class="px-3 py-2">{{ $act->duration }}</td>
                        <td class="px-3 py-2 font-mono">{{ $act->triggered_by }}</td>
                        <td class="px-3 py-2 text-slate-500">{{ $act->recorded_at }}</td>
                    </tr>
                @empty
                    <tr>
                        <td colspan="6" class="px-3 py-4 text-center text-slate-400">No actuation records yet.</td>
                    </tr>
                @endforelse
            </tbody>
        </table>
    </div>
</section>
@endif
@endsection

@push('scripts')
<script>
const ctx = document.getElementById('agronomistChart');
if (ctx) {
    const chart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                { label: 'pH', data: [], borderColor: '#059669', backgroundColor: 'rgba(5,150,105,0.1)', tension: 0.25 },
                { label: 'Water Temp (°C)', data: [], borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,0.1)', tension: 0.25 },
                { label: 'TDS / 100 (ppm)', data: [], borderColor: '#d97706', backgroundColor: 'rgba(217,119,6,0.1)', tension: 0.25 }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: false } }
        }
    });

    async function refreshLive() {
        try {
            const res = await fetch('{{ route("telemetry.live", ["node_code" => $selectedNode?->node_code ?? "node_01", "limit" => 25]) }}');
            if (!res.ok) return;
            const data = await res.json();
            const logs = data.logs || [];
            chart.data.labels = logs.map(l => (l.recorded_at || '').slice(11, 19));
            chart.data.datasets[0].data = logs.map(l => l.pH);
            chart.data.datasets[1].data = logs.map(l => l.water_temp);
            chart.data.datasets[2].data = logs.map(l => l.tds ? Number((l.tds / 100).toFixed(2)) : null);
            chart.update();
        } catch (_) {}
    }
    refreshLive();
    setInterval(refreshLive, 5000);
}
</script>
@endpush
