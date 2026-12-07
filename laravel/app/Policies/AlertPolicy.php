<?php

namespace App\Policies;

use App\Models\Alert;
use App\Models\User;

class AlertPolicy
{
    public function viewAny(User $user): bool
    {
        return $user->isAdmin() || $user->isAgronomist() || $user->isOperator();
    }

    public function acknowledge(User $user, Alert $alert): bool
    {
        return $user->isOperator();
    }

    public function resolve(User $user, Alert $alert): bool
    {
        return $user->isOperator();
    }
}
