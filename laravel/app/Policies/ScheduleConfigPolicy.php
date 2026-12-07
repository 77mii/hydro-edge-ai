<?php

namespace App\Policies;

use App\Models\ScheduleConfig;
use App\Models\User;

class ScheduleConfigPolicy
{
    public function viewAny(User $user): bool
    {
        return $user->isAdmin() || $user->isAgronomist();
    }

    public function update(User $user, ?ScheduleConfig $config = null): bool
    {
        return $user->isAgronomist();
    }
}
