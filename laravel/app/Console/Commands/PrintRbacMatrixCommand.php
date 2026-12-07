<?php

namespace App\Console\Commands;

use App\Models\Alert;
use App\Models\Node;
use App\Models\Role;
use App\Models\ScheduleConfig;
use App\Models\ThresholdConfig;
use App\Models\User;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Gate;

class PrintRbacMatrixCommand extends Command
{
    protected $signature = 'rbac:matrix';

    protected $description = 'Verify and print the Separation of Duties RBAC Matrix in Markdown format';

    public function handle(): int
    {
        $roles = [
            Role::UNVERIFIED_GUEST => User::query()->whereHas('role', fn ($q) => $q->where('name', Role::UNVERIFIED_GUEST))->first(),
            Role::ADMINISTRATOR => User::query()->whereHas('role', fn ($q) => $q->where('name', Role::ADMINISTRATOR))->first(),
            Role::AGRONOMIST => User::query()->whereHas('role', fn ($q) => $q->where('name', Role::AGRONOMIST))->first(),
            Role::OPERATOR => User::query()->whereHas('role', fn ($q) => $q->where('name', Role::OPERATOR))->first(),
        ];

        $node = Node::query()->where('node_code', 'node_01')->first() ?? new Node(['node_code' => 'node_01']);
        $alert = new Alert(['status' => Alert::STATUS_UNACKNOWLEDGED]);

        $checks = [
            'View Executive KPIs & Audit Trail' => fn (User $u): bool => Gate::forUser($u)->allows('view-admin-kpis'),
            'User CRUD & Role Elevation' => fn (User $u): bool => Gate::forUser($u)->allows('create', User::class),
            'Node Registry CRUD' => fn (User $u): bool => Gate::forUser($u)->allows('create', Node::class),
            'Read Live Telemetry (sensor_logs)' => fn (User $u): bool => Gate::forUser($u)->allows('view-live-telemetry'),
            'Export Telemetry CSV' => fn (User $u): bool => Gate::forUser($u)->allows('export-sensor-logs'),
            'Read Threshold & Schedule Configs' => fn (User $u): bool => Gate::forUser($u)->allows('view-configs'),
            'Edit Thresholds (Downlink MQTT QoS 1)' => fn (User $u): bool => Gate::forUser($u)->allows('update', ThresholdConfig::class),
            'Edit Schedules (Downlink MQTT QoS 1)' => fn (User $u): bool => Gate::forUser($u)->allows('update', ScheduleConfig::class),
            'Trigger MANUAL_OVERRIDE' => fn (User $u): bool => Gate::forUser($u)->allows('triggerOverride', $node),
            'Read Actuation Logs' => fn (User $u): bool => Gate::forUser($u)->allows('view-actuation-logs'),
            'Read Alerts' => fn (User $u): bool => Gate::forUser($u)->allows('viewAny', Alert::class),
            'Acknowledge / Resolve Kanban Alerts' => fn (User $u): bool => Gate::forUser($u)->allows('acknowledge', $alert),
            'Toggle Node Maintenance Mode' => fn (User $u): bool => Gate::forUser($u)->allows('toggleMaintenance', $node),
        ];

        $this->line('| Capability / Protected Action | Unverified Guest | Administrator | Agronomist | Operator |');
        $this->line('| :--- | :---: | :---: | :---: | :---: |');

        foreach ($checks as $label => $fn) {
            $cols = [$label];
            foreach ($roles as $user) {
                if ($user === null) {
                    $cols[] = 'N/A';
                    continue;
                }
                $cols[] = $fn($user) ? 'ALLOW (200/302)' : 'DENY (403)';
            }
            $this->line('| '.implode(' | ', $cols).' |');
        }

        return self::SUCCESS;
    }
}
