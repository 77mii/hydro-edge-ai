@extends('layouts.app')

@section('title', 'Register — Hydro-Edge-AI')

@section('content')
<div class="mx-auto mt-12 max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
    <div class="mb-6 text-center">
        <h1 class="text-xl font-bold text-slate-900">Create Account</h1>
        <p class="mt-1 text-sm text-slate-500">New registrations require Administrator role approval before accessing telemetry.</p>
    </div>

    <form method="POST" action="{{ route('register.store') }}" class="space-y-4">
        @csrf
        <div>
            <label for="name" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Full Name</label>
            <input id="name" name="name" type="text" value="{{ old('name') }}" required
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <div>
            <label for="email" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Email</label>
            <input id="email" name="email" type="email" value="{{ old('email') }}" required
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <div>
            <label for="password" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Password</label>
            <input id="password" name="password" type="password" required
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <div>
            <label for="password_confirmation" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Confirm Password</label>
            <input id="password_confirmation" name="password_confirmation" type="password" required
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <button type="submit" class="w-full rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700">
            Submit Registration
        </button>
    </form>

    <div class="mt-4 text-center text-xs text-slate-500">
        Already registered? <a href="{{ route('login') }}" class="font-semibold text-emerald-700 hover:underline">Sign In</a>
    </div>
</div>
@endsection
