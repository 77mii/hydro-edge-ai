<?php

namespace App\Services;

use Illuminate\Support\Facades\DB;

/**
 * Resolves MQTT node_code identifiers to database primary keys using a per-worker in-memory map.
 */
class NodeResolverService
{
    /**
     * @var array<string, int>
     */
    private static array $codeToId = [];

    private static bool $warmed = false;

    public function resolveId(string $nodeCode): ?int
    {
        $this->warmIfNeeded();

        if (isset(self::$codeToId[$nodeCode])) {
            return self::$codeToId[$nodeCode];
        }

        $id = DB::table('nodes')
            ->where('node_code', $nodeCode)
            ->where('is_active', true)
            ->value('id');

        if ($id !== null) {
            self::$codeToId[$nodeCode] = (int) $id;

            return (int) $id;
        }

        return null;
    }

    /**
     * @param  array<int, string>  $nodeCodes
     * @return array<string, int>
     */
    public function resolveMany(array $nodeCodes): array
    {
        $this->warmIfNeeded();

        $resolved = [];
        $missing = [];

        foreach (array_unique($nodeCodes) as $code) {
            if (isset(self::$codeToId[$code])) {
                $resolved[$code] = self::$codeToId[$code];
            } else {
                $missing[] = $code;
            }
        }

        if (!empty($missing)) {
            $rows = DB::table('nodes')
                ->whereIn('node_code', $missing)
                ->where('is_active', true)
                ->pluck('id', 'node_code');

            foreach ($rows as $code => $id) {
                $intId = (int) $id;
                self::$codeToId[(string) $code] = $intId;
                $resolved[(string) $code] = $intId;
            }
        }

        return $resolved;
    }

    public static function clearCache(): void
    {
        self::$codeToId = [];
        self::$warmed = false;
    }

    private function warmIfNeeded(): void
    {
        if (self::$warmed) {
            return;
        }

        $rows = DB::table('nodes')
            ->where('is_active', true)
            ->pluck('id', 'node_code');

        foreach ($rows as $code => $id) {
            self::$codeToId[(string) $code] = (int) $id;
        }

        self::$warmed = true;
    }
}
