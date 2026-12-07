<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class ActuationLog extends Model
{
    public $timestamps = false;

    public const TRIGGER_AI_AUTO = 'AI_AUTO';
    public const TRIGGER_SCHEDULED = 'SCHEDULED';
    public const TRIGGER_MANUAL_OVERRIDE = 'MANUAL_OVERRIDE';

    protected $fillable = [
        'node_id',
        'actuator_type',
        'action_state',
        'duration',
        'triggered_by',
        'recorded_at',
        'run_tag',
    ];

    protected function casts(): array
    {
        return [
            'duration' => 'integer',
        ];
    }

    public function node(): BelongsTo
    {
        return $this->belongsTo(Node::class);
    }
}
