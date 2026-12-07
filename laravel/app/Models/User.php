<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Foundation\Auth\User as Authenticatable;
use Illuminate\Notifications\Notifiable;

class User extends Authenticatable
{
    /** @use HasFactory<\Database\Factories\UserFactory> */
    use HasFactory, Notifiable;

    /**
     * @var list<string>
     */
    protected $fillable = [
        'name',
        'email',
        'password',
        'role_id',
    ];

    /**
     * @var list<string>
     */
    protected $hidden = [
        'password',
        'remember_token',
    ];

    protected function casts(): array
    {
        return [
            'email_verified_at' => 'datetime',
            'password' => 'hashed',
        ];
    }

    protected static function booted(): void
    {
        static::creating(function (User $user): void {
            if (empty($user->role_id)) {
                $guestRole = Role::firstOrCreate(
                    ['name' => Role::UNVERIFIED_GUEST],
                    ['display_name' => 'Unverified Guest']
                );
                $user->role_id = $guestRole->id;
            }
        });
    }

    public function role(): BelongsTo
    {
        return $this->belongsTo(Role::class);
    }

    public function roleName(): string
    {
        $this->loadMissing('role');

        return $this->role?->name ?? Role::UNVERIFIED_GUEST;
    }

    public function hasRole(string ...$roles): bool
    {
        return in_array($this->roleName(), $roles, true);
    }

    public function isAdmin(): bool
    {
        return $this->roleName() === Role::ADMINISTRATOR;
    }

    public function isAgronomist(): bool
    {
        return $this->roleName() === Role::AGRONOMIST;
    }

    public function isOperator(): bool
    {
        return $this->roleName() === Role::OPERATOR;
    }

    public function isGuest(): bool
    {
        return $this->roleName() === Role::UNVERIFIED_GUEST;
    }
}
