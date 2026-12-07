<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Node extends Model
{
    protected $fillable = [
        'node_code',
        'name',
        'location',
        'is_active',
        'maintenance_mode',
        'last_seen_at',
    ];

    protected function casts(): array
    {
        return [
            'is_active' => 'boolean',
            'maintenance_mode' => 'boolean',
            'last_seen_at' => 'datetime',
        ];
    }

    public function sensorLogs(): HasMany
    {
        return $this->hasMany(SensorLog::class);
    }

    public function thresholdConfigs(): HasMany
    {
        return $this->hasMany(ThresholdConfig::class);
    }

    public function scheduleConfigs(): HasMany
    {
        return $this->hasMany(ScheduleConfig::class);
    }

    public function actuationLogs(): HasMany
    {
        return $this->hasMany(ActuationLog::class);
    }

    public function alerts(): HasMany
    {
        return $this->hasMany(Alert::class);
    }

    public function scopePhysical(Builder $query): Builder
    {
        return $query->where('node_code', 'not like', 'sim_%');
    }
}
