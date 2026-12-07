<?php

namespace Database\Seeders;

use App\Models\Node;
use App\Models\Role;
use App\Models\ScheduleConfig;
use App\Models\ThresholdConfig;
use App\Models\User;
use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;

class DatabaseSeeder extends Seeder
{
    /**
     * Seed the application's database with roles, users, physical node_01, and 500 virtual benchmark nodes.
     */
    public function run(): void
    {
        $rolesData = [
            Role::UNVERIFIED_GUEST => 'Unverified Guest',
            Role::ADMINISTRATOR => 'Administrator',
            Role::AGRONOMIST => 'Agronomist',
            Role::OPERATOR => 'Operator',
        ];

        $roleIds = [];
        foreach ($rolesData as $name => $displayName) {
            $role = Role::updateOrCreate(
                ['name' => $name],
                ['display_name' => $displayName]
            );
            $roleIds[$name] = $role->id;
        }

        $passwordHash = Hash::make('password123');

        $accounts = [
            ['email' => 'admin@hydro.test', 'name' => 'System Administrator', 'role' => Role::ADMINISTRATOR],
            ['email' => 'agronomist@hydro.test', 'name' => 'Lead Agronomist', 'role' => Role::AGRONOMIST],
            ['email' => 'operator@hydro.test', 'name' => 'Field Operator', 'role' => Role::OPERATOR],
            ['email' => 'guest@hydro.test', 'name' => 'Unverified Guest', 'role' => Role::UNVERIFIED_GUEST],
        ];

        foreach ($accounts as $account) {
            User::updateOrCreate(
                ['email' => $account['email']],
                [
                    'name' => $account['name'],
                    'password' => $passwordHash,
                    'role_id' => $roleIds[$account['role']],
                    'email_verified_at' => now(),
                ]
            );
        }

        $node01 = Node::updateOrCreate(
            ['node_code' => 'node_01'],
            [
                'name' => 'Indoor NFT Rack 1',
                'location' => 'Greenhouse Zone A - NFT Rack 1',
                'is_active' => true,
                'maintenance_mode' => false,
            ]
        );

        foreach (ThresholdConfig::defaultPakcoyThresholds() as $threshold) {
            ThresholdConfig::updateOrCreate(
                [
                    'node_id' => $node01->id,
                    'param_type' => $threshold['param_type'],
                ],
                [
                    'min_value' => $threshold['min_value'],
                    'max_value' => $threshold['max_value'],
                    'target_value' => $threshold['target_value'],
                ]
            );
        }

        ScheduleConfig::updateOrCreate(
            [
                'node_id' => $node01->id,
                'actuator_type' => 'GROW_LIGHT',
            ],
            [
                'time_on' => '06:00:00',
                'time_off' => '18:00:00',
            ]
        );

        $now = now()->format('Y-m-d H:i:s');
        $virtualNodes = [];
        for ($i = 1; $i <= 500; $i++) {
            $code = sprintf('sim_node_%03d', $i);
            $virtualNodes[] = [
                'node_code' => $code,
                'name' => sprintf('Virtual Benchmark Node %03d', $i),
                'location' => 'Locust Virtual Cluster',
                'is_active' => true,
                'maintenance_mode' => false,
                'created_at' => $now,
                'updated_at' => $now,
            ];
        }

        DB::table('nodes')->upsert(
            $virtualNodes,
            ['node_code'],
            ['name', 'location', 'is_active', 'maintenance_mode', 'updated_at']
        );
    }
}
