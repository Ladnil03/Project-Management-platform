import { Link } from "react-router-dom";
import { Brand } from "../../components/Identity";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth, type Org } from "../auth/AuthContext";

export function OrgOnboardingPage() {
  const { refreshOrgs, setActiveOrgId, logout, activeOrg, user } = useAuth();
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
    <main>
      <header className="flex justify-between items-center gap-3 p-4 sm:px-10 sm:py-6">
        <Brand />
        {user && (
          <button
            onClick={() => void logout().then(() => navigate("/login"))}
            className="quiet"
          >
            Sign out
          </button>
        )}
      </header>
      <div className="mx-auto max-w-lg px-5 py-8 sm:py-16 space-y-8">
        <div>
          {activeOrg && (
            <Link className="back-link mb-4" to="/projects">
              ← Back to projects
            </Link>
          )}
          <h1 className="sm:text-[32px]">Set up your workspace</h1>
          <p className="mt-2 text-muted">
            Create a new organisation or join one with an invitation.
          </p>
        </div>
        {error && (
          <div role="alert" className="notice error">
            {error}
          </div>
        )}
        <form onSubmit={(e) => void handleCreateOrg(e)} className="space-y-4">
          <label htmlFor="org_name">Organisation name</label>
          <input
            id="org_name"
            required
            minLength={2}
            placeholder="Acme Engineering"
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            className="w-full -mt-2 block"
          />
          <button type="submit" disabled={busy} className="primary w-full">
            Create organisation
          </button>
        </form>
        <form onSubmit={(e) => void handleAcceptInvite(e)} className="section">
          <h2>Have an invitation?</h2>
          <label htmlFor="invite_token">Invitation token</label>
          <input
            id="invite_token"
            required
            placeholder="Paste the token from your admin"
            value={inviteToken}
            onChange={(e) => setInviteToken(e.target.value)}
            className="w-full -mt-2 block"
          />
          <button type="submit" disabled={busy} className="secondary w-full">
            Join organisation
          </button>
        </form>
      </div>
    </main>
  );
}
