<?php

use App\Http\Controllers\AdminController;
use App\Http\Controllers\AgronomistController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\DashboardController;
use App\Http\Controllers\OperatorController;
use App\Http\Controllers\TelemetryController;
use Illuminate\Support\Facades\Route;

Route::get('/', fn () => auth()->check() ? redirect()->route('dashboard') : redirect()->route('login'));

Route::middleware('guest')->group(function (): void {
    Route::get('/login', [AuthController::class, 'showLogin'])->name('login');
    Route::post('/login', [AuthController::class, 'login'])->name('login.attempt');
    Route::get('/register', [AuthController::class, 'showRegister'])->name('register');
    Route::post('/register', [AuthController::class, 'register'])->name('register.store');
});

Route::post('/logout', [AuthController::class, 'logout'])
    ->middleware('auth')
    ->name('logout');

Route::middleware('auth')->group(function (): void {
    Route::get('/dashboard', [DashboardController::class, 'index'])->name('dashboard');

    // Administrator-Only Governance & Registry
    Route::middleware('role:administrator')->prefix('admin')->name('admin.')->group(function (): void {
        Route::get('/kpis', [AdminController::class, 'kpis'])->name('kpis');
        Route::get('/users', [AdminController::class, 'usersIndex'])->name('users.index');
        Route::post('/users', [AdminController::class, 'storeUser'])->name('users.store');
        Route::patch('/users/{user}/role', [AdminController::class, 'updateUserRole'])->name('users.role');
        Route::delete('/users/{user}', [AdminController::class, 'destroyUser'])->name('users.destroy');

        Route::get('/nodes', [AdminController::class, 'nodesIndex'])->name('nodes.index');
        Route::post('/nodes', [AdminController::class, 'storeNode'])->name('nodes.store');
        Route::patch('/nodes/{node}', [AdminController::class, 'updateNode'])->name('nodes.update');
        Route::delete('/nodes/{node}', [AdminController::class, 'destroyNode'])->name('nodes.destroy');
    });

    // Shared Telemetry & Audit Reads (strictly gated per role)
    Route::middleware('role:administrator,agronomist,operator')->group(function (): void {
        Route::get('/telemetry/live', [TelemetryController::class, 'live'])->name('telemetry.live');
        Route::get('/alerts', [TelemetryController::class, 'alerts'])->name('alerts.index');
    });

    Route::middleware('role:administrator,agronomist')->group(function (): void {
        Route::get('/telemetry/export', [TelemetryController::class, 'exportCsv'])->name('telemetry.export');
        Route::get('/configs/view', [TelemetryController::class, 'configs'])->name('configs.view');
        Route::get('/actuations', [TelemetryController::class, 'actuations'])->name('actuations.index');
    });

    // Agronomist-Only Control & Overrides
    Route::middleware('role:agronomist')->group(function (): void {
        Route::put('/nodes/{node}/thresholds', [AgronomistController::class, 'updateThresholds'])->name('nodes.thresholds.update');
        Route::put('/nodes/{node}/schedules', [AgronomistController::class, 'updateSchedules'])->name('nodes.schedules.update');
        Route::post('/nodes/{node}/override', [AgronomistController::class, 'triggerOverride'])->name('nodes.override');
    });

    // Operator-Only Logistics Kanban & Maintenance Mode
    Route::middleware('role:operator')->group(function (): void {
        Route::patch('/alerts/{alert}/acknowledge', [OperatorController::class, 'acknowledgeAlert'])->name('alerts.acknowledge');
        Route::patch('/alerts/{alert}/resolve', [OperatorController::class, 'resolveAlert'])->name('alerts.resolve');
        Route::patch('/nodes/{node}/maintenance', [OperatorController::class, 'toggleMaintenance'])->name('nodes.maintenance');
    });
});
