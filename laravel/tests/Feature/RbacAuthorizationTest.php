<?php

namespace Tests\Feature;

use App\Models\ActuationLog;
use App\Models\Alert;
use App\Models\Node;
use App\Models\Role;
use App\Models\SensorLog;
use App\Models\User;
use App\Services\NodeResolverService;
use Database\Seeders\DatabaseSeeder;
use Illuminate\Foundation\Testing\DatabaseTransactions;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class RbacAuthorizationTest extends TestCase
{
    use DatabaseTransactions;

    private User $guest;
    private User $admin;
    private User $agronomist;
    private User $operator;
    private Node $node01;

    protected function setUp(): void
    {
        parent::setUp();

        NodeResolverService::clearCache();

        if (Role::query()->count() === 0 || Node::query()->where('node_code', 'node_01')->doesntExist()) {
            $this->seed(DatabaseSeeder::class);
        }

        Http::fake([
            '*nodered*' => Http::response([
                'status' => 'published',
                'topic' => 'hydro/node_01/down/test',
                'ts_ms' => 1732780000000,
            ], 200),
        ]);

        $this->guest = User::query()->where('email', 'guest@hydro.test')->firstOrFail();
        $this->admin = User::query()->where('email', 'admin@hydro.test')->firstOrFail();
        $this->agronomist = User::query()->where('email', 'agronomist@hydro.test')->firstOrFail();
        $this->operator = User::query()->where('email', 'operator@hydro.test')->firstOrFail();
        $this->node01 = Node::query()->where('node_code', 'node_01')->firstOrFail();
    }

    public function test_self_registration_always_assigns_unverified_guest_role(): void
    {
        $response = $this->post('/register', [
            'name' => 'New Researcher',
            'email' => 'new.researcher@hydro.test',
            'password' => 'password123',
            'password_confirmation' => 'password123',
            'role_id' => Role::query()->where('name', Role::ADMINISTRATOR)->value('id'),
        ]);

        $response->assertRedirect('/dashboard');

        $created = User::query()->where('email', 'new.researcher@hydro.test')->firstOrFail();
        $this->assertSame(Role::UNVERIFIED_GUEST, $created->roleName());
    }

    public function test_dashboard_renders_role_specific_views(): void
    {
        $this->actingAs($this->guest)
            ->get('/dashboard')
            ->assertOk()
            ->assertSee('Pending Administrator Approval');

        $this->actingAs($this->admin)
            ->get('/dashboard')
            ->assertOk()
            ->assertSee('Administrator Control Center');

        $this->actingAs($this->agronomist)
            ->get('/dashboard')
            ->assertOk()
            ->assertSee('Agronomist Threshold, Schedule & Override Console');

        $this->actingAs($this->operator)
            ->get('/dashboard')
            ->assertOk()
            ->assertSee('Operator Physical Logistics Kanban');
    }

    public function test_rbac_matrix_across_all_four_roles(): void
    {
        $alert = Alert::create([
            'node_id' => $this->node01->id,
            'alert_type' => 'THRESHOLD_BREACH',
            'severity' => 'warning',
            'message' => 'Test breach for RBAC matrix',
            'status' => Alert::STATUS_UNACKNOWLEDGED,
        ]);

        // 1. Unverified Guest: forbidden on every operational endpoint
        $this->actingAs($this->guest)->get('/admin/kpis')->assertForbidden();
        $this->actingAs($this->guest)->get('/admin/users')->assertForbidden();
        $this->actingAs($this->guest)->get('/admin/nodes')->assertForbidden();
        $this->actingAs($this->guest)->get('/telemetry/live')->assertForbidden();
        $this->actingAs($this->guest)->get('/telemetry/export')->assertForbidden();
        $this->actingAs($this->guest)->get('/configs/view')->assertForbidden();
        $this->actingAs($this->guest)->get('/actuations')->assertForbidden();
        $this->actingAs($this->guest)->get('/alerts')->assertForbidden();
        $this->actingAs($this->guest)->put("/nodes/{$this->node01->id}/thresholds", [])->assertForbidden();
        $this->actingAs($this->guest)->put("/nodes/{$this->node01->id}/schedules", [])->assertForbidden();
        $this->actingAs($this->guest)->post("/nodes/{$this->node01->id}/override", [])->assertForbidden();
        $this->actingAs($this->guest)->patch("/alerts/{$alert->id}/acknowledge")->assertForbidden();
        $this->actingAs($this->guest)->patch("/alerts/{$alert->id}/resolve")->assertForbidden();
        $this->actingAs($this->guest)->patch("/nodes/{$this->node01->id}/maintenance")->assertForbidden();

        // 2. Administrator: User/Node CRUD, KPIs, Read-Only & CSV export allowed; Control/Kanban/Maintenance forbidden
        $this->actingAs($this->admin)->get('/admin/kpis')->assertOk();
        $this->actingAs($this->admin)->get('/admin/users')->assertOk();
        $this->actingAs($this->admin)->get('/admin/nodes')->assertOk();
        $this->actingAs($this->admin)->get('/telemetry/live')->assertOk();
        $this->actingAs($this->admin)->get('/telemetry/export')->assertOk();
        $this->actingAs($this->admin)->get('/configs/view')->assertOk();
        $this->actingAs($this->admin)->get('/actuations')->assertOk();
        $this->actingAs($this->admin)->get('/alerts')->assertOk();

        $agronomistRoleId = Role::query()->where('name', Role::AGRONOMIST)->value('id');
        $this->actingAs($this->admin)
            ->postJson('/admin/users', [
                'name' => 'Temp User',
                'email' => 'temp.user@hydro.test',
                'password' => 'password123',
                'role_id' => $agronomistRoleId,
            ])
            ->assertCreated();

        $this->actingAs($this->admin)
            ->postJson('/admin/nodes', [
                'node_code' => 'node_99',
                'name' => 'Test Rack 99',
                'location' => 'Zone Z',
            ])
            ->assertCreated();

        $this->actingAs($this->admin)->put("/nodes/{$this->node01->id}/thresholds", [])->assertForbidden();
        $this->actingAs($this->admin)->put("/nodes/{$this->node01->id}/schedules", [])->assertForbidden();
        $this->actingAs($this->admin)->post("/nodes/{$this->node01->id}/override", [])->assertForbidden();
        $this->actingAs($this->admin)->patch("/alerts/{$alert->id}/acknowledge")->assertForbidden();
        $this->actingAs($this->admin)->patch("/alerts/{$alert->id}/resolve")->assertForbidden();
        $this->actingAs($this->admin)->patch("/nodes/{$this->node01->id}/maintenance")->assertForbidden();

        // 3. Agronomist: Threshold/Schedule/Override + Telemetry/Actuation/Export allowed; Admin & Kanban & Maintenance forbidden
        $this->actingAs($this->agronomist)->get('/admin/kpis')->assertForbidden();
        $this->actingAs($this->agronomist)->get('/admin/users')->assertForbidden();
        $this->actingAs($this->agronomist)->postJson('/admin/nodes', ['node_code' => 'node_98', 'name' => 'X'])->assertForbidden();
        $this->actingAs($this->agronomist)->get('/telemetry/live')->assertOk();
        $this->actingAs($this->agronomist)->get('/telemetry/export')->assertOk();
        $this->actingAs($this->agronomist)->get('/configs/view')->assertOk();
        $this->actingAs($this->agronomist)->get('/actuations')->assertOk();
        $this->actingAs($this->agronomist)->get('/alerts')->assertOk();

        $this->actingAs($this->agronomist)
            ->putJson("/nodes/{$this->node01->id}/thresholds", [
                'thresholds' => [
                    ['param_type' => 'pH', 'min_value' => 5.6, 'max_value' => 6.4, 'target_value' => 6.0],
                ],
            ])
            ->assertOk();

        $this->actingAs($this->agronomist)
            ->putJson("/nodes/{$this->node01->id}/schedules", [
                'actuator_type' => 'GROW_LIGHT',
                'time_on' => '06:30:00',
                'time_off' => '18:30:00',
            ])
            ->assertOk();

        $this->actingAs($this->agronomist)
            ->postJson("/nodes/{$this->node01->id}/override", [
                'actuator_type' => 'PUMP_PH_DOWN',
                'action_state' => 'ON',
                'duration' => 3,
            ])
            ->assertCreated();

        $this->actingAs($this->agronomist)->patch("/alerts/{$alert->id}/acknowledge")->assertForbidden();
        $this->actingAs($this->agronomist)->patch("/alerts/{$alert->id}/resolve")->assertForbidden();
        $this->actingAs($this->agronomist)->patch("/nodes/{$this->node01->id}/maintenance")->assertForbidden();

        // 4. Operator: Live Telemetry, Alerts, Kanban Ack/Resolve, Maintenance allowed; Admin, Export, Configs, Actuations, Agronomist controls forbidden
        $this->actingAs($this->operator)->get('/admin/kpis')->assertForbidden();
        $this->actingAs($this->operator)->get('/admin/users')->assertForbidden();
        $this->actingAs($this->operator)->get('/admin/nodes')->assertForbidden();
        $this->actingAs($this->operator)->get('/telemetry/export')->assertForbidden();
        $this->actingAs($this->operator)->get('/configs/view')->assertForbidden();
        $this->actingAs($this->operator)->get('/actuations')->assertForbidden();
        $this->actingAs($this->operator)->put("/nodes/{$this->node01->id}/thresholds", [])->assertForbidden();
        $this->actingAs($this->operator)->put("/nodes/{$this->node01->id}/schedules", [])->assertForbidden();
        $this->actingAs($this->operator)->post("/nodes/{$this->node01->id}/override", [])->assertForbidden();

        $this->actingAs($this->operator)->get('/telemetry/live')->assertOk();
        $this->actingAs($this->operator)->get('/alerts')->assertOk();
        $this->actingAs($this->operator)
            ->patchJson("/nodes/{$this->node01->id}/maintenance", ['maintenance_mode' => true])
            ->assertOk();
        $this->assertTrue($this->node01->fresh()->maintenance_mode);
    }

    public function test_kanban_state_machine_rejects_direct_resolve_and_requires_acknowledge_first(): void
    {
        $alert = Alert::create([
            'node_id' => $this->node01->id,
            'alert_type' => 'PH_DOWN_EMPTY',
            'severity' => 'critical',
            'message' => 'Reservoir empty detected',
            'action_required' => 'Refill pH Down container and verify peristaltic tubing',
            'status' => Alert::STATUS_UNACKNOWLEDGED,
        ]);

        // Direct Unacknowledged -> Resolved MUST fail with 422
        $this->actingAs($this->operator)
            ->patch("/alerts/{$alert->id}/resolve")
            ->assertStatus(422);

        $this->assertSame(Alert::STATUS_UNACKNOWLEDGED, $alert->fresh()->status);

        // Step 1: Acknowledge -> 200
        $this->actingAs($this->operator)
            ->patchJson("/alerts/{$alert->id}/acknowledge")
            ->assertOk();

        $alert->refresh();
        $this->assertSame(Alert::STATUS_ACKNOWLEDGED, $alert->status);
        $this->assertSame($this->operator->id, $alert->acknowledged_by);
        $this->assertNotNull($alert->acknowledged_at);

        // Step 2: Resolve -> 200
        $this->actingAs($this->operator)
            ->patchJson("/alerts/{$alert->id}/resolve")
            ->assertOk();

        $alert->refresh();
        $this->assertSame(Alert::STATUS_RESOLVED, $alert->status);
        $this->assertNotNull($alert->resolved_at);
    }

    public function test_stage3_sensor_fault_and_stage4_auto_resolved_lifecycle(): void
    {
        // Support Stage 3 DS18B20 water_temp: null telemetry payload
        $this->postJson('/api/v1/ingest/direct', [
            'node_id' => 'node_01',
            'ts' => 1732780000123,
            'pH' => 6.00,
            'tds' => 700.0,
            'water_temp' => null,
            'air_temp' => 23.0,
            'humidity' => 68.0,
            'actuator_type' => 'IDLE',
            'action_state' => 'OFF',
            'duration' => 0,
            'triggered_by' => 'AI_AUTO',
            'fault_flags' => ['DS18B20_DISCONNECTED'],
        ])->assertCreated();

        $this->assertDatabaseHas('sensor_logs', [
            'node_id' => $this->node01->id,
            'water_temp' => null,
        ]);

        // Stage 3 status opens SENSOR_FAULT
        $this->postJson('/api/v1/ingest/status', [
            'node_id' => 'node_01',
            'stage' => 3,
            'event' => 'SENSOR_FAULT',
            'fault_flags' => ['DS18B20_DISCONNECTED'],
        ])->assertOk()->assertJson(['fault_opened' => true]);

        $faultAlert = Alert::query()
            ->where('node_id', $this->node01->id)
            ->where('alert_type', 'SENSOR_FAULT')
            ->firstOrFail();

        $this->assertSame(Alert::STATUS_UNACKNOWLEDGED, $faultAlert->status);

        // Stage 4 status transitions open SENSOR_FAULT -> AUTO_RESOLVED
        $this->postJson('/api/v1/ingest/status', [
            'node_id' => 'node_01',
            'stage' => 4,
            'event' => 'AUTO_RESOLVED',
            'recovered' => true,
        ])->assertOk()->assertJson(['auto_resolved_count' => 1]);

        $faultAlert->refresh();
        $this->assertSame(Alert::STATUS_AUTO_RESOLVED, $faultAlert->status);
        $this->assertNotNull($faultAlert->resolved_at);
    }

    public function test_thermal_warning_and_empty_reservoir_correlation_and_benchmark_alert_skip(): void
    {
        // Thermal warning on water_temp > 28.00
        $this->postJson('/api/v1/ingest/direct', [
            'node_id' => 'node_01',
            'ts' => 1732780001000,
            'pH' => 6.00,
            'tds' => 700.0,
            'water_temp' => 29.40,
            'air_temp' => 23.0,
            'humidity' => 70.0,
            'actuator_type' => 'IDLE',
            'action_state' => 'OFF',
            'duration' => 0,
            'triggered_by' => 'AI_AUTO',
        ])->assertCreated();

        $this->assertDatabaseHas('alerts', [
            'node_id' => $this->node01->id,
            'alert_type' => 'THERMAL_WARNING',
            'status' => Alert::STATUS_UNACKNOWLEDGED,
        ]);

        // Empty-reservoir correlation: 3 consecutive AI_AUTO PUMP_PH_DOWN pulses with negligible pH change (< 0.05)
        for ($i = 0; $i < 3; $i++) {
            $this->postJson('/api/v1/ingest/direct', [
                'node_id' => 'node_01',
                'ts' => 1732780002000 + ($i * 1000),
                'pH' => 6.45 - ($i * 0.01),
                'tds' => 700.0,
                'water_temp' => 24.5,
                'air_temp' => 23.0,
                'humidity' => 70.0,
                'actuator_type' => 'PUMP_PH_DOWN',
                'action_state' => 'ON',
                'duration' => 2,
                'triggered_by' => 'AI_AUTO',
            ])->assertCreated();
        }

        $this->assertDatabaseHas('alerts', [
            'node_id' => $this->node01->id,
            'alert_type' => 'PH_DOWN_EMPTY',
            'severity' => 'critical',
            'status' => Alert::STATUS_UNACKNOWLEDGED,
        ]);

        // Benchmark run_tag / sim_node skips alert evaluation cleanly
        $alertCountBefore = Alert::query()->count();
        $this->postJson('/api/v1/ingest/direct', [
            'node_id' => 'sim_node_001',
            'ts' => 1732780010000,
            'pH' => 8.90,
            'tds' => 200.0,
            'water_temp' => 35.0,
            'air_temp' => 30.0,
            'humidity' => 40.0,
            'actuator_type' => 'IDLE',
            'action_state' => 'OFF',
            'duration' => 0,
            'triggered_by' => 'AI_AUTO',
            'run_tag' => 'test_bench_skip',
        ])->assertCreated();

        $this->assertSame($alertCountBefore, Alert::query()->count());
        $this->assertDatabaseHas('sensor_logs', ['run_tag' => 'test_bench_skip']);
        $this->assertDatabaseHas('actuation_logs', ['run_tag' => 'test_bench_skip']);
    }
}
