<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Role extends Model
{
    public const UNVERIFIED_GUEST = 'unverified_guest';
    public const ADMINISTRATOR = 'administrator';
    public const AGRONOMIST = 'agronomist';
    public const OPERATOR = 'operator';

    public const ALL = [
        self::UNVERIFIED_GUEST,
        self::ADMINISTRATOR,
        self::AGRONOMIST,
        self::OPERATOR,
    ];

    protected $fillable = [
        'name',
        'display_name',
    ];

    public function users(): HasMany
    {
        return $this->hasMany(User::class);
    }
}
