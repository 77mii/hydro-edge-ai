<?php

namespace App\Providers;

use App\Models\Alert;
use App\Models\Node;
use App\Models\ScheduleConfig;
use App\Models\ThresholdConfig;
use App\Models\User;
use App\Policies\AlertPolicy;
use App\Policies\NodePolicy;
use App\Policies\ScheduleConfigPolicy;
use App\Policies\ThresholdConfigPolicy;
use App\Policies\UserPolicy;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        //
    }

    public function boot(): void
    {
        Gate::policy(User::class, UserPolicy::class);
        Gate::policy(Node::class, NodePolicy::class);
        Gate::policy(ThresholdConfig::class, ThresholdConfigPolicy::class);
        Gate::policy(ScheduleConfig::class, ScheduleConfigPolicy::class);
        Gate::policy(Alert::class, AlertPolicy::class);

        Gate::define('view-admin-kpis', fn (User $user): bool => $user->isAdmin());
        Gate::define('view-live-telemetry', fn (User $user): bool => $user->isAdmin() || $user->isAgronomist() || $user->isOperator());
        Gate::define('export-sensor-logs', fn (User $user): bool => $user->isAdmin() || $user->isAgronomist());
        Gate::define('view-actuation-logs', fn (User $user): bool => $user->isAdmin() || $user->isAgronomist());
        Gate::define('view-configs', fn (User $user): bool => $user->isAdmin() || $user->isAgronomist());
        Gate::define('edit-thresholds', fn (User $user): bool => $user->isAgronomist());
        Gate::define('edit-schedules', fn (User $user): bool => $user->isAgronomist());
        Gate::define('trigger-override', fn (User $user): bool => $user->isAgronomist());
        Gate::define('manage-alerts-kanban', fn (User $user): bool => $user->isOperator());
        Gate::define('toggle-maintenance', fn (User $user): bool => $user->isOperator());
    }
}
