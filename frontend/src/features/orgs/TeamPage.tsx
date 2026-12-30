import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

interface Member {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

interface InvitationResponse {
  id: string;
  email: string;
  role: string;
  invite_token: string;
}

export function TeamPage() {
  const { activeOrg } = useAuth();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"admin" | "manager" | "member">("member");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canInvite = activeOrg?.role === "owner" || activeOrg?.role === "admin";

  const membersQuery = useQuery({
    queryKey: ["org-members", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () => apiFetch<Member[]>(`/api/v1/orgs/${activeOrg!.id}/members`),
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      apiFetch<InvitationResponse>(
        `/api/v1/orgs/${activeOrg!.id}/invitations`,
        {
          method: "POST",
          body: JSON.stringify({ email, role }),
        },
      ),
    onSuccess: (data) => {
      setCreatedToken(data.invite_token);
      setEmail("");
      setError(null);
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to invite.");
    },
  });

  const updateRoleMutation = useMutation({
    mutationFn: (vars: { membershipId: string; newRole: string }) =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/members/${vars.membershipId}`, {
        method: "PATCH",
        body: JSON.stringify({ role: vars.newRole }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["org-members", activeOrg?.id],
      });
    },
  });

  function handleInvite(e: FormEvent) {
    e.preventDefault();
    setCreatedToken(null);
    inviteMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Team</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage members and roles in {activeOrg?.name}.
        </p>
      </div>

      {canInvite && (
        <form
          onSubmit={handleInvite}
          className="rounded-xl border border-slate-200 bg-white p-5 space-y-4"
        >
          <h2 className="font-medium text-slate-900">Invite a member</h2>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}
          {createdToken && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
              Invitation created! Share this token with the invitee:{" "}
              <code className="font-mono font-semibold break-all">
                {createdToken}
              </code>
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            <input
              type="email"
              required
              placeholder="teammate@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="flex-1 min-w-56 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={role}
              onChange={(e) =>
                setRole(e.target.value as "admin" | "manager" | "member")
              }
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="member">Member</option>
              <option value="manager">Manager</option>
              {activeOrg?.role === "owner" && (
                <option value="admin">Admin</option>
              )}
            </select>
            <button
              type="submit"
              disabled={inviteMutation.isPending}
              className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {inviteMutation.isPending ? "Inviting…" : "Send invite"}
            </button>
          </div>
        </form>
      )}

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        {membersQuery.isLoading ? (
          <p className="p-6 text-sm text-slate-500">Loading team members…</p>
        ) : membersQuery.isError ? (
          <p className="p-6 text-sm text-red-600">Failed to load members.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Email</th>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {membersQuery.data?.map((m) => (
                <tr key={m.membership_id}>
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {m.full_name}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{m.email}</td>
                  <td className="px-4 py-3">
                    {canInvite && m.role !== "owner" ? (
                      <select
                        value={m.role}
                        onChange={(e) =>
                          updateRoleMutation.mutate({
                            membershipId: m.membership_id,
                            newRole: e.target.value,
                          })
                        }
                        className="rounded border border-slate-300 px-2 py-1 text-xs capitalize"
                      >
                        <option value="member">member</option>
                        <option value="manager">manager</option>
                        {activeOrg?.role === "owner" && (
                          <option value="admin">admin</option>
                        )}
                      </select>
                    ) : (
                      <span className="capitalize rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                        {m.role}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {m.is_active ? "Active" : "Inactive"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
