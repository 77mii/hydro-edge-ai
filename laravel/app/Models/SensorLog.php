<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class SensorLog extends Model
{
    public $timestamps = false;

    protected $fillable = [
        'node_id',
        'pH',
        'tds',
        'water_temp',
        'air_temp',
        'humidity',
        'recorded_at',
        'tx_ts_ms',
        'rx_ts_ms',
        'nodered_delay_ms',
        'run_tag',
    ];

    protected function casts(): array
    {
        return [
            'pH' => 'float',
            'tds' => 'float',
            'water_temp' => 'float',
            'air_temp' => 'float',
            'humidity' => 'float',
            'tx_ts_ms' => 'integer',
            'rx_ts_ms' => 'integer',
            'nodered_delay_ms' => 'float',
        ];
    }

    public function node(): BelongsTo
    {
        return $this->belongsTo(Node::class);
    }
}
