<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Enforces role-based access control on web and internal dashboard endpoints.
 */
class EnsureRole
{
    public function handle(Request $request, Closure $next, string ...$roles): Response
    {
        $user = $request->user();

        if ($user === null) {
            abort(401, 'Authentication required.');
        }

        $user->loadMissing('role');

        if (!$user->hasRole(...$roles)) {
            abort(403, 'Forbidden: your role is not authorized for this resource.');
        }

        return $next($request);
    }
}
