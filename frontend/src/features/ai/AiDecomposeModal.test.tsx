// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AiDecomposeModal } from "./AiDecomposeModal";

describe("AiDecomposeModal", () => {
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
});
