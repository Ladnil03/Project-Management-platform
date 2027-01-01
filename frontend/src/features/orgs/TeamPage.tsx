import { Avatar } from "../../components/Identity";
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
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Team</h1>
          <p>{activeOrg?.name}</p>
        </div>
      </header>
      {canInvite && (
        <form onSubmit={handleInvite} className="space-y-4">
          <h2>Invite a member</h2>
          {error && (
            <p role="alert" className="notice error">
              {error}
            </p>
          )}
          {createdToken && (
            <div role="status" className="notice success">
              Share this invitation token with your teammate.{" "}
              <code className="block mt-1 font-mono break-all">
                {createdToken}
              </code>
            </div>
          )}
          <div className="form-strip max-w-3xl">
            <label className="grow max-sm:basis-full">
              Email address
              <input
                type="email"
                required
                placeholder="teammate@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label className="w-40 max-sm:flex-1">
              Role
              <select
                value={role}
                onChange={(e) =>
                  setRole(e.target.value as "admin" | "manager" | "member")
                }
              >
                <option value="member">Member</option>
                <option value="manager">Manager</option>
                {activeOrg?.role === "owner" && (
                  <option value="admin">Admin</option>
                )}
              </select>
            </label>
            <button
              type="submit"
              disabled={inviteMutation.isPending}
              className="primary"
            >
              {inviteMutation.isPending ? "Inviting…" : "Send invite"}
            </button>
          </div>
        </form>
      )}
      {updateRoleMutation.isError && (
        <p role="alert" className="notice error">
          Could not change the role. Check your permissions and try again.
        </p>
      )}
      {membersQuery.isLoading ? (
        <p role="status" className="text-muted">
          Loading team members…
        </p>
      ) : membersQuery.isError ? (
        <p role="alert" className="notice error">
          Failed to load members.
        </p>
      ) : (
        <table className="w-full text-left table-fixed border-b border-line sm:border-t">
          <thead className="data-label max-sm:sr-only">
            <tr>
              <th className="py-3 font-medium">Member</th>
              <th className="w-36 font-medium">Role</th>
              <th className="w-24 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {membersQuery.data?.map((m) => (
              <tr
                key={m.membership_id}
                className="border-t border-line max-sm:grid max-sm:grid-cols-[1fr_auto] max-sm:items-center max-sm:gap-y-3 max-sm:py-4"
              >
                <td className="sm:py-4 sm:pr-4 max-sm:col-span-2">
                  <div className="flex gap-3 items-center">
                    <Avatar name={m.full_name} />
                    <div className="min-w-0">
                      <p className="font-medium">{m.full_name}</p>
                      <p className="text-muted text-[13px]">{m.email}</p>
                    </div>
                  </div>
                </td>
                <td className="max-sm:pl-11">
                  {canInvite && m.role !== "owner" ? (
                    <select
                      value={m.role}
                      aria-label={`Role for ${m.full_name}`}
                      disabled={
                        updateRoleMutation.isPending &&
                        updateRoleMutation.variables.membershipId ===
                          m.membership_id
                      }
                      onChange={(e) =>
                        updateRoleMutation.mutate({
                          membershipId: m.membership_id,
                          newRole: e.target.value,
                        })
                      }
                      className="min-h-9 w-28 rounded-md text-[13px] px-2 py-1 capitalize border-ink/25"
                    >
                      <option value="member">Member</option>
                      <option value="manager">Manager</option>
                      {(activeOrg?.role === "owner" || m.role === "admin") && (
                        <option
                          value="admin"
                          disabled={activeOrg?.role !== "owner"}
                        >
                          Admin
                        </option>
                      )}
                    </select>
                  ) : (
                    <span className="capitalize sm:pl-2 text-[13px]">
                      {m.role}
                    </span>
                  )}
                </td>
                <td className="text-muted text-[13px]">
                  {m.is_active ? "Active" : "Inactive"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
