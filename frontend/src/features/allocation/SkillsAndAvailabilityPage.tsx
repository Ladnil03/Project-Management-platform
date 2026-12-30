import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

interface Skill {
  id: string;
  name: string;
}

interface AvailabilityDay {
  weekday: number;
  hours_per_day: number;
}

interface Leave {
  id: string;
  membership_id: string;
  start_date: string;
  end_date: string;
  status: string;
  reason: string;
}

interface Weights {
  w_skill: number;
  w_availability: number;
  w_performance: number;
  w_priority: number;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function SkillsAndAvailabilityPage() {
  const { activeOrg } = useAuth();
  const qc = useQueryClient();
  const [skillsText, setSkillsText] = useState("");
  const [days, setDays] = useState<AvailabilityDay[]>([]);
  const [leaveStart, setLeaveStart] = useState("");
  const [leaveEnd, setLeaveEnd] = useState("");
  const [leaveReason, setLeaveReason] = useState("");
  const [weights, setWeights] = useState<Weights>({
    w_skill: 0.4,
    w_availability: 0.3,
    w_performance: 0.2,
    w_priority: 0.1,
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const isAdmin = activeOrg?.role === "owner" || activeOrg?.role === "admin";
  const isManagerPlus = isAdmin || activeOrg?.role === "manager";

  const mySkillsQ = useQuery({
    queryKey: ["my-skills", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<Skill[]>(`/api/v1/orgs/${activeOrg!.id}/members/me/skills`),
  });

  const availQ = useQuery({
    queryKey: ["my-avail", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<AvailabilityDay[]>(
        `/api/v1/orgs/${activeOrg!.id}/members/me/availability`,
      ),
  });

  const leavesQ = useQuery({
    queryKey: ["leaves", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () => apiFetch<Leave[]>(`/api/v1/orgs/${activeOrg!.id}/leaves`),
  });

  const weightsQ = useQuery({
    queryKey: ["alloc-weights", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<Weights>(`/api/v1/orgs/${activeOrg!.id}/allocation/weights`),
  });

  useEffect(() => {
    if (mySkillsQ.data) {
      setSkillsText(mySkillsQ.data.map((s) => s.name).join(", "));
    }
  }, [mySkillsQ.data]);

  useEffect(() => {
    if (availQ.data) setDays(availQ.data);
  }, [availQ.data]);

  useEffect(() => {
    if (weightsQ.data) setWeights(weightsQ.data);
  }, [weightsQ.data]);

  const saveSkills = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/members/me/skills`, {
        method: "PUT",
        body: JSON.stringify({
          skills: skillsText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      }),
    onSuccess: () => {
      setErr(null);
      setMsg("Skills updated.");
      void qc.invalidateQueries({ queryKey: ["my-skills", activeOrg?.id] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : "Failed."),
  });

  const saveAvail = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/members/me/availability`, {
        method: "PUT",
        body: JSON.stringify({ days }),
      }),
    onSuccess: () => {
      setErr(null);
      setMsg("Availability updated.");
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : "Failed."),
  });

  const createLeave = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/leaves`, {
        method: "POST",
        body: JSON.stringify({
          start_date: leaveStart,
          end_date: leaveEnd,
          reason: leaveReason,
        }),
      }),
    onSuccess: () => {
      setLeaveStart("");
      setLeaveEnd("");
      setLeaveReason("");
      setErr(null);
      setMsg("Leave recorded.");
      void qc.invalidateQueries({ queryKey: ["leaves", activeOrg?.id] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : "Failed."),
  });

  const updateLeave = useMutation({
    mutationFn: (vars: { id: string; status: "approved" | "rejected" }) =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/leaves/${vars.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: vars.status }),
      }),
    onSuccess: () =>
      void qc.invalidateQueries({ queryKey: ["leaves", activeOrg?.id] }),
  });

  const saveWeights = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/allocation/weights`, {
        method: "PUT",
        body: JSON.stringify(weights),
      }),
    onSuccess: () => {
      setErr(null);
      setMsg("Scoring weights saved.");
    },
    onError: (e) =>
      setErr(e instanceof ApiError ? e.message : "Invalid weights."),
  });

  function handleLeave(e: FormEvent) {
    e.preventDefault();
    createLeave.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Skills & Availability
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Used by the deterministic Smart Allocation engine to match tasks
          fairly.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {msg}
        </div>
      )}
      {err && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {err}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="font-medium text-slate-900">My Skills</h2>
          <input
            aria-label="My skills"
            value={skillsText}
            onChange={(e) => setSkillsText(e.target.value)}
            placeholder="python, fastapi, react, postgres"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            onClick={() => saveSkills.mutate()}
            className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
          >
            Save skills
          </button>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="font-medium text-slate-900">Weekly Working Hours</h2>
          <div className="grid grid-cols-7 gap-2">
            {days.map((d, idx) => (
              <div key={d.weekday} className="text-center">
                <label className="block text-xs text-slate-500">
                  {WEEKDAYS[d.weekday]}
                </label>
                <input
                  type="number"
                  min="0"
                  max="24"
                  step="0.5"
                  value={d.hours_per_day}
                  onChange={(e) =>
                    setDays((prev) =>
                      prev.map((x, i) =>
                        i === idx
                          ? { ...x, hours_per_day: Number(e.target.value) || 0 }
                          : x,
                      ),
                    )
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-1.5 py-1 text-xs text-center"
                />
              </div>
            ))}
          </div>
          <button
            onClick={() => saveAvail.mutate()}
            className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
          >
            Save availability
          </button>
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <h2 className="font-medium text-slate-900">Leave Requests</h2>
        <form onSubmit={handleLeave} className="flex flex-wrap gap-3">
          <input
            type="date"
            required
            value={leaveStart}
            onChange={(e) => setLeaveStart(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="date"
            required
            value={leaveEnd}
            onChange={(e) => setLeaveEnd(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Reason (optional)"
            value={leaveReason}
            onChange={(e) => setLeaveReason(e.target.value)}
            className="flex-1 min-w-48 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white"
          >
            Request leave
          </button>
        </form>

        <div className="divide-y divide-slate-200 text-sm">
          {leavesQ.data?.map((lv) => (
            <div
              key={lv.id}
              className="py-2.5 flex items-center justify-between gap-4"
            >
              <div>
                <span className="font-medium">
                  {lv.start_date} → {lv.end_date}
                </span>{" "}
                <span className="text-slate-500">{lv.reason}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs capitalize">
                  {lv.status}
                </span>
                {isManagerPlus && lv.status === "pending" && (
                  <>
                    <button
                      onClick={() =>
                        updateLeave.mutate({ id: lv.id, status: "approved" })
                      }
                      className="text-xs text-emerald-700 hover:underline"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() =>
                        updateLeave.mutate({ id: lv.id, status: "rejected" })
                      }
                      className="text-xs text-red-600 hover:underline"
                    >
                      Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {isAdmin && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="font-medium text-slate-900">
            Organisation Allocation Weights (must sum to 1.0)
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
            {(
              [
                ["w_skill", "Skill Match"],
                ["w_availability", "Availability"],
                ["w_performance", "Past Accuracy"],
                ["w_priority", "Priority Fit"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label className="block text-xs text-slate-600">{label}</label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={weights[key]}
                  onChange={(e) =>
                    setWeights((w) => ({
                      ...w,
                      [key]: Number(e.target.value),
                    }))
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
                />
              </div>
            ))}
          </div>
          <button
            onClick={() => saveWeights.mutate()}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            Save weights
          </button>
        </section>
      )}
    </div>
  );
}
