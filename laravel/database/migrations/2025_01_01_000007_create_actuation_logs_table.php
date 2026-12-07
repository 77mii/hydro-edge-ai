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
        Schema::create('actuation_logs', function (Blueprint $table) {
            $table->id();
            $table->foreignId('node_id')->constrained('nodes')->cascadeOnDelete();
            $table->string('actuator_type', 64);
            $table->string('action_state', 32);
            $table->integer('duration')->default(0);
            $table->enum('triggered_by', ['AI_AUTO', 'SCHEDULED', 'MANUAL_OVERRIDE']);
            $table->timestamp('recorded_at', 3);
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
        Schema::dropIfExists('actuation_logs');
    }
};
