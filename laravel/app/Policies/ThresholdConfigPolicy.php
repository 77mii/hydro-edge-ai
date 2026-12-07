<?php

namespace App\Policies;

use App\Models\ThresholdConfig;
use App\Models\User;

class ThresholdConfigPolicy
{
    public function viewAny(User $user): bool
    {
        return $user->isAdmin() || $user->isAgronomist();
    }

    public function update(User $user, ?ThresholdConfig $config = null): bool
    {
        return $user->isAgronomist();
    }
}
