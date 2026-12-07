@extends('layouts.app')

@section('title', 'Sign In — Hydro-Edge-AI')

@section('content')
<div class="mx-auto mt-12 max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
    <div class="mb-6 text-center">
        <div class="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-600 text-lg font-bold text-white">HE</div>
        <h1 class="text-xl font-bold text-slate-900">Hydro-Edge-AI Portal</h1>
        <p class="mt-1 text-sm text-slate-500">Sign in to access your role-governed workspace</p>
    </div>

    <form method="POST" action="{{ route('login.attempt') }}" class="space-y-4">
        @csrf
        <div>
            <label for="email" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Email</label>
            <input id="email" name="email" type="email" value="{{ old('email') }}" required autofocus
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <div>
            <label for="password" class="block text-xs font-semibold uppercase tracking-wide text-slate-600">Password</label>
            <input id="password" name="password" type="password" required
                class="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none">
        </div>
        <div class="flex items-center justify-between text-xs">
            <label class="flex items-center gap-2 text-slate-600">
                <input type="checkbox" name="remember" class="rounded border-slate-300 text-emerald-600">
                Keep me signed in
            </label>
            <a href="{{ route('register') }}" class="font-semibold text-emerald-700 hover:underline">Register account</a>
        </div>
        <button type="submit" class="w-full rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700">
            Sign In
        </button>
    </form>

    <div class="mt-6 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
        <div class="mb-1 font-semibold text-slate-700">Demo RBAC Accounts (password: <code>password123</code>)</div>
        <div>Admin: <code>admin@hydro.test</code> &middot; Agronomist: <code>agronomist@hydro.test</code></div>
        <div>Operator: <code>operator@hydro.test</code> &middot; Guest: <code>guest@hydro.test</code></div>
    </div>
</div>
@endsection
