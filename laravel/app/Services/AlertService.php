<?php

namespace App\Services;

use App\Models\Alert;
use App\Models\User;
use DomainException;

/**
 * Enforces the Operator Logistics Kanban alert state machine.
 */
class AlertService
{
    public function acknowledge(Alert $alert, User $operator): Alert
    {
        if ($alert->status !== Alert::STATUS_UNACKNOWLEDGED) {
            throw new DomainException(
                "Only Unacknowledged alerts can be acknowledged (current status: {$alert->status})."
            );
        }

        $alert->update([
            'status' => Alert::STATUS_ACKNOWLEDGED,
            'acknowledged_by' => $operator->id,
            'acknowledged_at' => now(),
        ]);

        return $alert->fresh(['node', 'acknowledger']);
    }

    public function resolve(Alert $alert, User $operator): Alert
    {
        if ($alert->status !== Alert::STATUS_ACKNOWLEDGED) {
            throw new DomainException(
                "Alert must be Acknowledged before resolving (current status: {$alert->status})."
            );
        }

        $alert->update([
            'status' => Alert::STATUS_RESOLVED,
            'resolved_at' => now(),
        ]);

        return $alert->fresh(['node', 'acknowledger']);
    }
}
