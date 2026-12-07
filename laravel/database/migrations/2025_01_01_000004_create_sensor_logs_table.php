<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        Schema::create('sensor_logs', function (Blueprint $table) {
            $table->id();
            $table->foreignId('node_id')->constrained('nodes')->cascadeOnDelete();
            $table->decimal('pH', 4, 2)->nullable();
            $table->decimal('tds', 8, 2)->nullable();
            $table->decimal('water_temp', 5, 2)->nullable();
            $table->decimal('air_temp', 5, 2)->nullable();
            $table->decimal('humidity', 5, 2)->nullable();
            $table->timestamp('recorded_at', 3)->index();
            $table->unsignedBigInteger('tx_ts_ms')->nullable();
            $table->unsignedBigInteger('rx_ts_ms')->nullable();
            $table->decimal('nodered_delay_ms', 10, 3)->nullable();
            $table->string('run_tag', 64)->nullable()->index();

            $table->index(['node_id', 'recorded_at']);
            $table->index(['run_tag', 'id']);
        });
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('sensor_logs');
    }
};
