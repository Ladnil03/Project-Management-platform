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
    onError: (e) =>
      setErr(
        e instanceof ApiError
          ? e.message
          : "Could not save changes. Please try again.",
      ),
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
    onError: (e) =>
      setErr(
        e instanceof ApiError
          ? e.message
          : "Could not save changes. Please try again.",
      ),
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
    onError: (e) =>
      setErr(
        e instanceof ApiError
          ? e.message
          : "Could not save changes. Please try again.",
      ),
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
    <div className="page max-w-5xl">
      <header className="page-header">
        <div>
          <h1>Skills & availability</h1>
          <p>
            Set the skills and hours used to recommend tasks and plan your
            schedule.
          </p>
        </div>
      </header>
      {err ? (
        <p role="alert" className="notice error">
          {err}
        </p>
      ) : (
        msg && (
          <p role="status" className="notice success">
            {msg}
          </p>
        )
      )}
      <section className="settings-group">
        <div>
          <h2>My skills</h2>
          <p className="mt-1 text-muted">Separate skills with commas.</p>
        </div>
        {mySkillsQ.isError ? (
          <p role="alert" className="notice error">
            Unable to load skills.
          </p>
        ) : (
          <div className="flex items-start gap-3 max-sm:flex-col">
            <input
              aria-label="My skills"
              value={skillsText}
              onChange={(e) => setSkillsText(e.target.value)}
              placeholder="Python, FastAPI, React"
              className="w-full"
              disabled={mySkillsQ.isLoading}
            />
            <button
              onClick={() => saveSkills.mutate()}
              disabled={saveSkills.isPending || mySkillsQ.isLoading}
              className="secondary"
            >
              Save skills
            </button>
          </div>
        )}
      </section>
      <section className="settings-group">
        <div>
          <h2>Working hours</h2>
          <p className="mt-1 text-muted">
            Available hours per day in a typical week.
          </p>
        </div>
        {availQ.isLoading ? (
          <p className="text-muted">Loading hours…</p>
        ) : availQ.isError ? (
          <p role="alert" className="notice error">
            Unable to load working hours.
          </p>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
              {days.map((d, idx) => (
                <label key={d.weekday} className="text-center">
                  {WEEKDAYS[d.weekday]}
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
                            ? {
                                ...x,
                                hours_per_day: Number(e.target.value) || 0,
                              }
                            : x,
                        ),
                      )
                    }
                    className="block mt-2 w-full px-1 text-center font-normal [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none"
                  />
                </label>
              ))}
            </div>
            <button
              onClick={() => saveAvail.mutate()}
              disabled={saveAvail.isPending}
              className="secondary"
            >
              Save availability
            </button>
          </div>
        )}
      </section>
      <section className="settings-group">
        <h2>Leave requests</h2>
        <div className="space-y-4">
          <form onSubmit={handleLeave} className="grid grid-cols-2 gap-3">
            <label>
              Start date
              <input
                type="date"
                required
                value={leaveStart}
                onChange={(e) => setLeaveStart(e.target.value)}
                className="block mt-1.5 w-full max-sm:text-sm max-sm:px-1.5"
              />
            </label>
            <label>
              End date
              <input
                type="date"
                required
                value={leaveEnd}
                onChange={(e) => setLeaveEnd(e.target.value)}
                className="block mt-1.5 w-full max-sm:text-sm max-sm:px-1.5"
              />
            </label>
            <label className="col-span-2">
              Reason (optional)
              <input
                value={leaveReason}
                onChange={(e) => setLeaveReason(e.target.value)}
                className="block mt-1.5 w-full"
              />
            </label>
            <button
              type="submit"
              disabled={createLeave.isPending}
              className="primary col-span-2 justify-self-start"
            >
              Request leave
            </button>
          </form>
          {leavesQ.isError && (
            <p className="notice error" role="alert">
              Could not load leave requests.
            </p>
          )}
          {updateLeave.isError && (
            <p className="notice error" role="alert">
              Could not update this leave request.
            </p>
          )}
          <ul>
            {leavesQ.data?.map((lv) => (
              <li
                key={lv.id}
                className="border-t border-line py-3 flex flex-wrap justify-between items-center gap-2"
              >
                <div>
                  <p className="font-medium">
                    {lv.start_date} – {lv.end_date}
                  </p>
                  <p className="text-muted">{lv.reason}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tag capitalize">{lv.status}</span>
                  {isManagerPlus && lv.status === "pending" && (
                    <>
                      <button
                        className="quiet"
                        disabled={updateLeave.isPending}
                        onClick={() =>
                          updateLeave.mutate({ id: lv.id, status: "approved" })
                        }
                      >
                        Approve
                      </button>
                      <button
                        className="quiet text-danger"
                        disabled={updateLeave.isPending}
                        onClick={() =>
                          updateLeave.mutate({ id: lv.id, status: "rejected" })
                        }
                      >
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </section>
      {isAdmin && (
        <section className="settings-group">
          <div>
            <h2>Allocation weights</h2>
            <p className="mt-1 text-muted">
              The four weights must add up to 1.0 for your organisation.
            </p>
          </div>
          {weightsQ.isError ? (
            <p role="alert" className="notice error">
              Could not load weights.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {(
                  [
                    ["w_skill", "Skill match"],
                    ["w_availability", "Availability"],
                    ["w_performance", "Past accuracy"],
                    ["w_priority", "Priority fit"],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key}>
                    {label}
                    <input
                      type="number"
                      step="0.05"
                      min="0"
                      max="1"
                      disabled={weightsQ.isLoading}
                      value={weights[key]}
                      onChange={(e) =>
                        setWeights((w) => ({
                          ...w,
                          [key]: Number(e.target.value),
                        }))
                      }
                      className="block mt-1.5 w-full font-normal"
                    />
                  </label>
                ))}
              </div>
              <button
                onClick={() => saveWeights.mutate()}
                disabled={saveWeights.isPending || weightsQ.isLoading}
                className="secondary"
              >
                Save weights
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
