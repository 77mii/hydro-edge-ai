<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class ThresholdConfig extends Model
{
    public const PARAMS = [
        'pH',
        'tds',
        'water_temp',
        'air_temp',
        'humidity',
    ];

    protected $fillable = [
        'node_id',
        'param_type',
        'min_value',
        'max_value',
        'target_value',
        'updated_by',
    ];

    protected function casts(): array
    {
        return [
            'min_value' => 'float',
            'max_value' => 'float',
            'target_value' => 'float',
        ];
    }

    public function node(): BelongsTo
    {
        return $this->belongsTo(Node::class);
    }

    public function updater(): BelongsTo
    {
        return $this->belongsTo(User::class, 'updated_by');
    }

    /**
     * Locked Pakcoy (Brassica rapa) default thresholds.
     *
     * @return array<int, array{param_type: string, min_value: float, max_value: float, target_value: float}>
     */
    public static function defaultPakcoyThresholds(): array
    {
        return [
            ['param_type' => 'pH', 'min_value' => 5.50, 'max_value' => 6.50, 'target_value' => 6.00],
            ['param_type' => 'tds', 'min_value' => 500.00, 'max_value' => 1400.00, 'target_value' => 500.00],
            ['param_type' => 'water_temp', 'min_value' => 22.00, 'max_value' => 28.00, 'target_value' => 25.00],
            ['param_type' => 'air_temp', 'min_value' => 20.00, 'max_value' => 25.00, 'target_value' => 22.50],
            ['param_type' => 'humidity', 'min_value' => 60.00, 'max_value' => 80.00, 'target_value' => 70.00],
        ];
    }
}
