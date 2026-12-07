<?php

use App\Http\Controllers\Api\IngestionController;
use Illuminate\Support\Facades\Route;

Route::prefix('v1/ingest')->group(function (): void {
    Route::post('/direct', [IngestionController::class, 'direct']);
    Route::post('/batch', [IngestionController::class, 'batch']);
    Route::post('/actuation', [IngestionController::class, 'actuation']);
    Route::post('/status', [IngestionController::class, 'status']);
});
