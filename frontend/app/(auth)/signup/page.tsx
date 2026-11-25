"use client";

import { useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { authApi } from "@/lib/api";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [level, setLevel] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!level) {
      setError("Choose your exam level");
      return;
    }
    setLoading(true);

    try {
      await authApi.signup(email, password, level);
      router.push("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-br from-slate-900 via-purple-950 to-slate-900 px-4 py-12 text-foreground">
      <div className="w-full max-w-md space-y-8">
        <div className="text-center">
          <Link
            href="/"
            className="inline-block text-sm text-muted-foreground transition-colors hover:text-accent"
          >
            ← Back to home
          </Link>
          <h1 className="mt-6 text-4xl font-bold tracking-tight">
            Dance<span className="text-accent">GPT</span>
          </h1>
          <p className="mt-2 text-muted-foreground">Create your account</p>
        </div>

        <Card>
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-4">
              <div>
                <label htmlFor="email" className="block text-sm font-medium text-slate-300">
                  Email
                </label>
                <Input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                />
              </div>

              <div>
                <label htmlFor="password" className="block text-sm font-medium text-slate-300">
                  Password
                </label>
                <Input
                  id="password"
                  type="password"
                  required
                  minLength={6}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                />
                <p className="mt-1 text-xs text-muted-foreground">Minimum 6 characters.</p>
              </div>

              <div>
                <label htmlFor="level" className="block text-sm font-medium text-slate-300">
                  Exam level
                </label>
                <select
                  id="level"
                  required
                  value={level}
                  onChange={(e) => setLevel(e.target.value)}
                  className="mt-1 block w-full rounded-lg border border-border bg-muted px-3 py-2.5 text-foreground focus:border-accent focus:outline-none focus:ring-2 focus:ring-ring/40"
                >
                  <option value="">Select your Gandharva exam</option>
                  <option value="Preliminary">Preliminary (Prarambhika)</option>
                  <option value="Junior">Junior (Praveshika)</option>
                  <option value="Intermediate">Intermediate (Madhyama)</option>
                  <option value="Senior">Senior (Visharad)</option>
                </select>
              </div>
            </div>

            {error ? <Alert>{error}</Alert> : null}

            <Button type="submit" disabled={loading} className="w-full" size="md">
              {loading ? "Creating account…" : "Sign up"}
            </Button>

            <p className="text-center text-sm text-muted-foreground">
              Already have an account?{" "}
              <Link href="/login" className="font-medium text-accent hover:text-accent-hover">
                Sign in
              </Link>
            </p>
          </form>
        </Card>
      </div>
    </main>
  );
}
