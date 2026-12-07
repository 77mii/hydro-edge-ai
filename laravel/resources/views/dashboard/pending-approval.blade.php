@extends('layouts.app')

@section('title', 'Pending Administrator Approval — Hydro-Edge-AI')

@section('content')
<div class="mx-auto mt-10 max-w-xl rounded-xl border border-amber-200 bg-white p-8 text-center shadow-sm">
    <div class="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-amber-100 text-amber-700 font-bold">
        !
    </div>
    <h1 class="text-xl font-bold text-slate-900">Pending Administrator Approval</h1>
    <p class="mt-2 text-sm text-slate-600">
        Your account (<span class="font-semibold">{{ $user->email }}</span>) currently holds the
        <span class="rounded bg-amber-50 px-2 py-0.5 font-mono text-xs font-semibold text-amber-800">unverified_guest</span>
        role.
    </p>
    <p class="mt-3 text-sm text-slate-500">
        Per Separation of Duties governance, operational dashboards, telemetry exports, threshold controls, and logistics boards are locked until an Administrator assigns your operational role (Agronomist or Operator).
    </p>
</div>
@endsection
