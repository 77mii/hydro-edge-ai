<?php

namespace App\Policies;

use App\Models\Node;
use App\Models\User;

class NodePolicy
{
    public function viewAny(User $user): bool
    {
        return $user->isAdmin() || $user->isAgronomist() || $user->isOperator();
    }

    public function create(User $user): bool
    {
        return $user->isAdmin();
    }

    public function update(User $user, Node $node): bool
    {
        return $user->isAdmin();
    }

    public function delete(User $user, Node $node): bool
    {
        return $user->isAdmin();
    }

    public function toggleMaintenance(User $user, Node $node): bool
    {
        return $user->isOperator();
    }

    public function triggerOverride(User $user, Node $node): bool
    {
        return $user->isAgronomist();
    }
}
