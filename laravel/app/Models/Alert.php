<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class Alert extends Model
{
    public const STATUS_UNACKNOWLEDGED = 'Unacknowledged';
    public const STATUS_ACKNOWLEDGED = 'Acknowledged';
    public const STATUS_RESOLVED = 'Resolved';
    public const STATUS_AUTO_RESOLVED = 'AUTO_RESOLVED';

    protected $fillable = [
        'node_id',
        'alert_type',
        'severity',
        'message',
        'action_required',
        'status',
        'acknowledged_by',
        'acknowledged_at',
        'resolved_at',
    ];

    protected function casts(): array
    {
        return [
            'acknowledged_at' => 'datetime',
            'resolved_at' => 'datetime',
        ];
    }

    public function node(): BelongsTo
    {
        return $this->belongsTo(Node::class);
    }

    public function acknowledger(): BelongsTo
    {
        return $this->belongsTo(User::class, 'acknowledged_by');
    }

    public function scopeOpen(Builder $query): Builder
    {
        return $query->whereIn('status', [
            self::STATUS_UNACKNOWLEDGED,
            self::STATUS_ACKNOWLEDGED,
        ]);
    }
}
