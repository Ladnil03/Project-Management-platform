import { useState, type ReactNode, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  CalendarDays,
  Check,
  CircleDashed,
  CircleDot,
} from "lucide-react";
import { Brand } from "../../components/Identity";
import { ApiError } from "../../lib/api";
import { useAuth } from "./AuthContext";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/projects");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Sign in"
      subtitle="Use your work email to access your projects."
    >
      {error && (
        <div role="alert" className="notice error mt-4">
          {error}
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-8 space-y-5">
        <div>
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-2 w-full min-h-12"
          />
        </div>
        <div>
          <label htmlFor="password">Password</label>
          <input
            id="password"
            autoComplete="current-password"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-2 w-full min-h-12"
          />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className="primary w-full min-h-12 mt-2"
        >
          {submitting ? "Signing in…" : "Sign in"} <ArrowRight size={17} />
        </button>
      </form>

      <p className="mt-6 text-sm text-muted">
        New here?{" "}
        <Link to="/register" className="text-link">
          Create an account
        </Link>
      </p>
    </AuthLayout>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setSubmitting(true);
    try {
      await register(email, password, fullName);
      navigate("/onboarding");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to register.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Create account"
      subtitle="Create an organisation or join your team with an invitation."
    >
      {error && (
        <div role="alert" className="notice error mt-4">
          {error}
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-8 space-y-5">
        <div>
          <label htmlFor="full_name">Full name</label>
          <input
            id="full_name"
            autoComplete="name"
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-2 w-full min-h-12"
          />
        </div>
        <div>
          <label htmlFor="reg_email">Work email</label>
          <input
            id="reg_email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-2 w-full min-h-12"
          />
        </div>
        <div>
          <label htmlFor="reg_password">Password (min 8 chars)</label>
          <input
            id="reg_password"
            autoComplete="new-password"
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-2 w-full min-h-12"
          />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className="primary w-full min-h-12 mt-2"
        >
          {submitting ? "Creating account…" : "Create account"}{" "}
          <ArrowRight size={17} />
        </button>
      </form>

      <p className="mt-6 text-sm text-muted">
        Already have an account?{" "}
        <Link to="/login" className="text-link">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}

function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[46fr_54fr]">
      <div className="flex flex-col px-6 py-7 sm:p-12 xl:px-20">
        <Brand />
        <div className="w-full max-w-[390px] mx-auto my-auto py-10 sm:py-16">
          <h1 className="text-[34px] sm:text-[38px]">{title}</h1>
          <p className="text-[15px] text-muted mt-2 leading-6">{subtitle}</p>
          {children}
        </div>
      </div>
      <aside
        aria-label="Example project schedule"
        className="bg-ice hidden lg:grid place-items-center px-10 xl:px-16"
      >
        <div className="w-full max-w-[600px]">
          <p className="text-[13px] font-medium flex gap-2 items-center">
            <CalendarDays size={16} /> Sample schedule
          </p>
          <h2 className="mt-4 mb-8 text-[clamp(32px,3vw,46px)] tracking-[-0.045em] leading-[1.1] text-balance">
            From requirements
            <br />
            to a realistic plan.
          </h2>
          <div className="rounded-xl bg-white border border-tint shadow-[0_12px_28px_-24px_var(--color-ink)]">
            <div className="flex justify-between p-5 items-center gap-3 border-b border-line">
              <h3 className="text-base">Customer portal</h3>
              <span className="text-muted text-xs">Release plan</span>
            </div>
            <div className="grid grid-cols-[minmax(150px,2.5fr)_repeat(5,1fr)] items-center p-5 gap-y-5">
              <span className="text-xs text-muted">Task</span>
              {["Mon", "Tue", "Wed", "Thu", "Fri"].map((day) => (
                <span className="text-xs text-muted text-center" key={day}>
                  {day}
                </span>
              ))}
              {[
                "Map invoice fields",
                "Build invoice API",
                "Add PDF download",
                "Test permissions",
              ].map((task, i) => {
                const Icon = [Check, CircleDot, CircleDashed, CircleDashed][i];
                return (
                  <div key={task} className="contents">
                    <span className="flex items-center gap-2 text-[13px] font-medium">
                      <Icon size={15} />
                      {task}
                    </span>
                    <div
                      className="col-span-5 grid grid-cols-5 py-1"
                      aria-hidden="true"
                    >
                      <span
                        className={`h-5 rounded ${["bg-ink col-span-1", "col-start-2 col-span-2 bg-accent", "col-start-3 col-span-2 bg-tint", "col-start-5 bg-tint"][i]}`}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </aside>
    </main>
  );
}
