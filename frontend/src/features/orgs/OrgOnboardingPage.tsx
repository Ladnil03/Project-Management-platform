import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth, type Org } from "../auth/AuthContext";

export function OrgOnboardingPage() {
  const { refreshOrgs, setActiveOrgId, logout } = useAuth();
  const navigate = useNavigate();
  const [orgName, setOrgName] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleCreateOrg(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const org = await apiFetch<Org>("/api/v1/orgs", {
        method: "POST",
        body: JSON.stringify({ name: orgName }),
      });
      await refreshOrgs();
      setActiveOrgId(org.id);
      navigate("/projects");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not create organisation.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleAcceptInvite(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const org = await apiFetch<Org>("/api/v1/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token: inviteToken.trim() }),
      });
      await refreshOrgs();
      setActiveOrgId(org.id);
      navigate("/projects");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not accept invitation.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-50 py-14 px-4">
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">
              Set up your workspace
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Create a new organisation or join an existing one with an invite
              token.
            </p>
          </div>
          <button
            onClick={() => void logout()}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-100"
          >
            Sign out
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        <div className="grid gap-6 md:grid-cols-2">
          <form
            onSubmit={(e) => void handleCreateOrg(e)}
            className="rounded-xl border border-slate-200 bg-white p-6 space-y-4"
          >
            <h2 className="font-semibold text-slate-900">
              Create organisation
            </h2>
            <div>
              <label
                htmlFor="org_name"
                className="block text-sm font-medium text-slate-700"
              >
                Organisation name
              </label>
              <input
                id="org_name"
                type="text"
                required
                minLength={2}
                placeholder="Acme Engineering"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-600 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              Create organisation
            </button>
          </form>

          <form
            onSubmit={(e) => void handleAcceptInvite(e)}
            className="rounded-xl border border-slate-200 bg-white p-6 space-y-4"
          >
            <h2 className="font-semibold text-slate-900">Accept invitation</h2>
            <div>
              <label
                htmlFor="invite_token"
                className="block text-sm font-medium text-slate-700"
              >
                Invitation token
              </label>
              <input
                id="invite_token"
                type="text"
                required
                placeholder="Paste token from admin"
                value={inviteToken}
                onChange={(e) => setInviteToken(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-600 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-50 disabled:opacity-50"
            >
              Join organisation
            </button>
          </form>
        </div>
      </div>
    </main>
  );
}
