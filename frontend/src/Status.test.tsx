// @vitest-environment jsdom
import { test, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Status } from "./Status";

test("recovers after a network failure", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockRejectedValueOnce(Error())
      .mockResolvedValueOnce(Response.json({ status: "ready" })),
  );
  const view = render(
    <QueryClientProvider client={new QueryClient()}>
      <Status />
    </QueryClientProvider>,
  );
  expect(screen.getByText("Checking services…")).toBeTruthy();
  expect(await screen.findByText("Readiness check failed")).toBeTruthy();
  fireEvent.click(screen.getByRole("button"));
  expect(await screen.findByText("Services ready")).toBeTruthy();
  view.unmount();
  vi.unstubAllGlobals();
});
