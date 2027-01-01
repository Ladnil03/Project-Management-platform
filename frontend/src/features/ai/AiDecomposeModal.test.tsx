// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AiDecomposeModal } from "./AiDecomposeModal";

describe("AiDecomposeModal", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("validates minimum requirement length before submitting", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const qc = new QueryClient();

    render(
      <QueryClientProvider client={qc}>
        <AiDecomposeModal
          orgId="org-1"
          projectId="proj-1"
          onClose={() => {}}
          onApproved={() => {}}
        />
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText("Project requirement"), {
      target: { value: "too short" },
    });
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Generate draft tasks" })
        .closest("form")!,
    );

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(
      "Requirement must be at least 10 characters.",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("keeps the final draft removed and preserves the requirement for editing", async () => {
    const requirement = "Allow customers to download PDF invoices.";
    const job = {
      id: "job-1",
      status: "completed",
      result_payload: {
        tasks: [
          {
            temp_id: "draft-1",
            title: "Add PDF download",
            description: "Download the invoice from order history.",
            estimated_hours: 4,
            required_skills: ["React"],
            dependencies: [],
            priority: "medium",
          },
        ],
      },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(Response.json({ id: job.id, status: "queued" }))
      .mockResolvedValueOnce(Response.json(job));
    vi.stubGlobal("fetch", fetchMock);
    const onApproved = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AiDecomposeModal
          orgId="org-1"
          projectId="proj-1"
          onClose={() => {}}
          onApproved={onApproved}
        />
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Project requirement"), {
      target: { value: requirement },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Generate draft tasks" }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }));
    expect(screen.queryByDisplayValue("Add PDF download")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Edit requirement" }));
    expect(screen.getByDisplayValue(requirement)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(onApproved).not.toHaveBeenCalled();
  });
});
